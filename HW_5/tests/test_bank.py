import ast
import contextlib
import copy
import io
import json
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from core.loader import load_modules
from core.events import OperationRejected
from core.protocols import AccountsAPI, AuthAPI

ROOT = Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads((ROOT / 'config.toml').read_text(encoding='utf-8'))

class BankTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cfg = copy.deepcopy(CONFIG)
        self.cfg['storage'] = {'backend': 'memory'}
        self.cfg['notifications']['channels'] = []
        self.ctx = self.make(self.cfg)
        self.register('alice')
        self.login('alice')
        self.a = self.cmd('open current RUB')
        self.b = self.cmd('open savings RUB')

    def make(self, config):
        ctx = load_modules(config)
        self.addCleanup(ctx.repo.close)
        return ctx

    def cmd(self, line):
        return self.ctx.cli.execute(line)

    def register(self, login, admin=False):
        with patch('bank_modules.auth.getpass', return_value='test-only-password'):
            self.cmd(('init-admin ' if admin else 'register ') + login)

    def login(self, login):
        with patch('bank_modules.auth.getpass', return_value='test-only-password'):
            self.cmd('login ' + login)

    def balance(self, key):
        return self.ctx.registry.get(AccountsAPI).get(key, active=False)['balance']

    def fund(self, amount='1000'):
        self.cmd(f'deposit {self.a} {amount}')

    def test_auth_and_roles(self):
        user = self.ctx.registry.get(AuthAPI).current()
        self.assertEqual(user['role'], 'client')
        self.assertNotEqual(user['hash'], 'test-only-password')
        with self.assertRaises(OperationRejected):
            self.cmd('audit')
        self.cmd('logout')
        with self.assertRaises(OperationRejected):
            self.cmd('accounts')
        with patch('bank_modules.auth.getpass', return_value='wrong-password'):
            with self.assertRaises(OperationRejected):
                self.cmd('login alice')
        self.login('alice')
        self.register('operator', admin=True)
        self.login('operator')
        self.assertEqual(self.ctx.registry.get(AuthAPI).current()['role'], 'admin')
        self.assertIn('user.registered', self.cmd('audit'))

    def test_accounts_and_validation(self):
        self.assertEqual(self.balance(self.a), 0)
        self.cmd(f'close {self.b}')
        with self.assertRaises(OperationRejected):
            self.cmd(f'deposit {self.b} 1')
        for value in ('0', '-1', 'NaN', '1.001', '1e3'):
            with self.subTest(value=value), self.assertRaises(OperationRejected):
                self.cmd(f'deposit {self.a} {value}')
        self.fund()
        with self.assertRaises(OperationRejected):
            self.cmd(f'close {self.a}')

    def test_full_transfer_and_bonus(self):
        self.fund()
        self.cmd(f'withdraw {self.a} 100')
        self.cmd(f'transfer {self.a} {self.b} 250')
        self.assertEqual((self.balance(self.a), self.balance(self.b)), (64750,25000))
        self.assertEqual(self.cmd('points'), 12)
        with self.assertRaises(OperationRejected):
            self.cmd(f'transfer {self.a} {self.b} 700')
        self.assertEqual(self.balance(self.a), 64750)
        self.cmd(f'transfer {self.a} ext:partner 50')
        self.assertEqual(self.balance(self.a), 59700)
        rows = json.loads(self.cmd(f'statement {self.a} - - transfer.completed'))
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['delta'], '-252.50')

    def test_limits_and_fraud(self):
        self.fund('40000')
        self.fund('40000')
        with self.assertRaisesRegex(OperationRejected, 'дневной'):
            self.fund('25000')
        with self.assertRaisesRegex(OperationRejected, 'антифрода'):
            self.cmd(f'deposit {self.b} 50000')
        self.assertEqual(self.balance(self.a), 8000000)
        self.assertEqual(self.balance(self.b), 0)
        self.assertTrue(any(r['event']=='fraud.detected' for r in self.ctx.repo.table('audit').values()))
        cfg = copy.deepcopy(self.cfg)
        cfg['limits']['monthly'] = '60000'
        self.ctx = self.make(cfg)
        self.register('alice'); self.login('alice'); self.a = self.cmd('open current')
        self.fund('40000')
        with self.assertRaisesRegex(OperationRejected, 'месячный'):
            self.fund('25000')

    def test_access_currency_and_insufficient_funds(self):
        self.fund()
        self.cmd('logout'); self.register('bob'); self.login('bob')
        own = self.cmd('open current USD')
        for command in (f'balance {self.a}', f'statement {self.a}', f'withdraw {self.a} 1'):
            with self.assertRaises(OperationRejected): self.cmd(command)
        self.cmd(f'deposit {own} 100')
        with self.assertRaises(OperationRejected): self.cmd(f'transfer {own} {self.a} 1')
        with self.assertRaises(OperationRejected): self.cmd(f'withdraw {own} 101')
        self.assertEqual(self.balance(own),10000)

    def test_export_and_reversal(self):
        self.fund(); self.cmd(f'transfer {self.a} {self.b} 250')
        original = json.loads(self.cmd(f'statement {self.a} - - transfer.completed'))[0]
        key = original['operation_id']
        for fmt in ('csv','json'):
            path = Path(self.temp.name) / f'out.{fmt}'
            self.cmd(f'export {self.a} {fmt} "{path}" - - transfer.completed')
            self.assertIn(key, path.read_text())
        self.assertEqual(json.loads(self.cmd(f'statement {self.a} 2000-01-01 2000-01-02')), [])
        with self.assertRaises(OperationRejected): self.cmd(f'reverse {key} error')
        self.register('operator', admin=True); self.login('operator')
        self.cmd(f'reverse {key} "test reversal"')
        self.assertEqual((self.balance(self.a), self.balance(self.b)), (100000,0))
        with self.assertRaises(OperationRejected): self.cmd(f'reverse {key} again')
        self.login('alice'); self.assertEqual(self.cmd('points'), 10)
        self.assertIn('operation.reversed', self.cmd(f'statement {self.a}'))

    def test_storage_switch(self):
        for backend in ('json','sqlite','memory'):
            with self.subTest(backend=backend):
                cfg = copy.deepcopy(self.cfg)
                cfg['storage'] = {'backend':backend,'path':str(Path(self.temp.name)/f'bank.{backend}')}
                self.ctx = self.make(cfg)
                self.register('alice'); self.login('alice'); key = self.cmd('open current')
                self.cmd(f'deposit {key} 20')
                self.ctx = self.make(cfg)
                if backend == 'memory':
                    with self.assertRaises(OperationRejected): self.login('alice')
                else:
                    self.login('alice'); self.assertEqual(self.balance(key),2000)

    def test_without_fees(self):
        cfg = copy.deepcopy(self.cfg)
        cfg['modules']['enabled'].remove('fees')
        self.ctx = self.make(cfg)
        self.register('alice'); self.login('alice')
        a=self.cmd('open current'); b=self.cmd('open current')
        self.cmd(f'deposit {a} 1000'); self.cmd(f'withdraw {a} 100'); self.cmd(f'transfer {a} {b} 250')
        self.assertEqual((self.balance(a), self.balance(b)), (65000,25000))
        self.assertNotIn('fee.charged', self.cmd(f'statement {a}'))

    def test_event_contract(self):
        captured = set()
        self.ctx.bus.subscribe('*', lambda name, event: captured.add(name), priority=-200)
        self.register('bob'); self.login('alice')
        a=self.cmd('open current'); self.cmd(f'close {a}')
        self.fund(); self.cmd(f'withdraw {self.a} 100'); self.cmd(f'transfer {self.a} {self.b} 250')
        with self.assertRaises(OperationRejected): self.cmd(f'transfer {self.a} {self.b} 700')
        with self.assertRaises(OperationRejected): self.cmd(f'deposit {self.b} 50000')
        key=json.loads(self.cmd(f'statement {self.a} - - transfer.completed'))[0]['operation_id']
        self.register('operator', admin=True); self.login('operator'); self.cmd(f'reverse {key} error')
        required=set('user.registered user.logged_in account.opened account.closed deposit.requested money.deposited withdrawal.requested money.withdrawn transfer.requested transfer.completed transfer.rejected fee.charged fraud.detected operation.reversed'.split())
        self.assertEqual(required-captured,set())

class IsolationTests(unittest.TestCase):
    def test_no_cross_module_imports(self):
        for file in (ROOT/'src').rglob('*.py'):
            relative = file.relative_to(ROOT/'src')
            if relative.parts[0] not in ('core','bank_modules','host'): continue
            for node in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
                imports = ([node.module or ''] if isinstance(node, ast.ImportFrom) and node.level==0 else [a.name for a in node.names] if isinstance(node, ast.Import) else [])
                for name in imports:
                    if relative.parts[0] in ('core','host'):
                        self.assertFalse(name.startswith('bank_modules'), str(file))
                    if relative.parts[0] == 'core': self.assertFalse(name.startswith('host'),str(file))
                    if relative.parts[0] == 'bank_modules':
                        self.assertFalse(name.startswith(('bank_modules','host')),str(file))
