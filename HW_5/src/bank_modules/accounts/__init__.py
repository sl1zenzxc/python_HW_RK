from core.module import BankModule
from core.protocols import AccountsAPI, AuthAPI
from core.events import OperationRejected
from core.utils import uid, now, display

class Accounts:
    def __init__(self, ctx):
        self.ctx = ctx

    def get(self, account_id, own=True, active=True):
        user = self.ctx.registry.get(AuthAPI).current()
        account = self.ctx.repo.table('accounts').get(account_id)
        if not account or (own and account['owner_id'] != user['id'] and user['role'] != 'admin'):
            raise OperationRejected('Счёт не найден или нет доступа')
        if active and account['closed']:
            raise OperationRejected('Счёт закрыт')
        return account.copy()

    def apply(self, changes):
        accounts = self.ctx.repo.table('accounts')
        for key, delta in changes.items():
            a = accounts.get(key)
            if not a or a['closed'] or a['balance'] + delta < 0:
                raise OperationRejected('Недостаточно средств или счёт недоступен')
        for key, delta in changes.items():
            accounts[key]['balance'] += delta

    def open(self, kind, currency='RUB'):
        user = self.ctx.registry.get(AuthAPI).current()
        currency = currency.upper()
        if kind not in ('current', 'savings') or currency not in ('RUB', 'USD', 'EUR'):
            raise OperationRejected('Тип: current/savings; валюта: RUB/USD/EUR')
        key = uid()[:12]
        a = {'id': key, 'owner_id': user['id'], 'type': kind, 'currency': currency, 'balance': 0, 'closed': False}
        with self.ctx.repo.transaction():
            self.ctx.repo.table('accounts')[key] = a
            self.ctx.bus.publish('account.opened', {'account_id': key, 'owner_id': user['id'], 'type': kind, 'currency': currency, 'ts': now()})
        return key

    def close(self, key):
        a = self.get(key)
        if a['balance']:
            raise OperationRejected('Закрыть можно только счёт с нулевым балансом')
        with self.ctx.repo.transaction():
            self.ctx.repo.table('accounts')[key]['closed'] = True
            self.ctx.bus.publish('account.closed', {'account_id': key, 'ts': now()})
        return 'Счёт закрыт'

    def balance(self, key):
        a = self.get(key, active=False)
        return f"{display(a['balance'])} {a['currency']}"

    def list(self):
        user = self.ctx.registry.get(AuthAPI).current()
        return '\n'.join(f"{a['id']} | {a['type']} | {display(a['balance'])} {a['currency']} | {'closed' if a['closed'] else 'active'}" for a in self.ctx.repo.table('accounts').values() if a['owner_id'] == user['id'] or user['role'] == 'admin') or 'Нет счетов'

class Module(BankModule):
    def initialize(self, ctx):
        self.api = Accounts(ctx)
        ctx.registry.register(AccountsAPI, self.api)
        ctx.bus.subscribe('operation.reversed', lambda _, e: self.api.apply(e['changes']), priority=-100)

    def register_commands(self, ctx):
        for name, fn, usage in [('open', self.api.open, 'open current|savings [RUB|USD|EUR]'), ('close', self.api.close, 'close ACCOUNT'), ('balance', self.api.balance, 'balance ACCOUNT'), ('accounts', self.api.list, 'accounts')]:
            ctx.cli.register(name, fn, usage)
