import concurrent.futures
import logging
import secrets
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import main
from main import Bank, Server, amount_cents


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.passwords = {user: secrets.token_hex(24) for user in ('admin', 'alice', 'bob')}
        self.path = Path(self.tmp.name) / 'bank.sqlite3'
        self.bank = Bank(self.path, self.passwords)

    def start_server(self, limit=4):
        server = Server(('127.0.0.1', 0), self.bank, limit=limit)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def connect(self, server):
        sock = socket.create_connection(server.server_address, timeout=3)
        reader = sock.makefile('rb')
        self.addCleanup(sock.close)
        self.addCleanup(reader.close)
        self.assertEqual(reader.readline().strip(), b'BANK SERVER READY')
        def request(line):
            sock.sendall((line + '\n').encode())
            return reader.readline().decode().strip()
        return sock, reader, request

    def test_passwords_and_login(self):
        with self.bank.db() as db:
            rows = db.execute('SELECT salt,digest FROM users').fetchall()
        self.assertEqual(len({r['salt'] for r in rows}), 3)
        self.assertTrue(all(len(r['digest']) == 32 for r in rows))
        self.assertIsNone(self.bank.login('local', 'alice', 'invalid')[0])
        self.assertEqual(self.bank.login('local', 'alice', self.passwords['alice'])[0], (2, 'user'))

    def test_login_limit(self):
        for _ in range(main.LOGIN_LIMIT):
            self.bank.login('local', 'alice', 'incorrect')
        self.assertEqual(self.bank.login('local', 'alice', self.passwords['alice'])[1], 'ERR|Too many attempts')
        self.assertEqual(self.bank.login('another', 'alice', self.passwords['alice'])[1], 'ERR|Too many attempts')

    def test_validation(self):
        for value in ('-1', '0', 'NaN', 'Infinity', '1.001', '1e3', '9999999999'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                amount_cents(value)
        self.assertEqual(amount_cents('2.5'), 250)
        self.assertTrue(self.bank.transfer(2, 2, 100, secrets.token_hex(16), '').startswith('ERR|'))
        self.assertTrue(self.bank.transfer(2, 3, -100, secrets.token_hex(16), '').startswith('ERR|'))
        self.assertEqual(self.bank.balance(2), 500_000)

    def test_concurrent_transfers(self):
        def send(_):
            return self.bank.transfer(2, 3, 40_000, secrets.token_hex(16), '')
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            replies = list(pool.map(send, range(20)))
        self.assertEqual(sum(r.startswith('OK|') for r in replies), 12)
        self.assertEqual(self.bank.balance(2), 20_000)
        self.assertEqual(self.bank.balance(2) + self.bank.balance(3), 510_000)
        self.assertEqual(len(self.bank.history(2)), 12)

    def test_persistent_replay(self):
        rid = secrets.token_hex(16)
        self.assertTrue(self.bank.transfer(2, 3, 100, rid, '').startswith('OK|'))
        restored = Bank(self.path, {})
        self.assertEqual(restored.transfer(2, 3, 100, rid, ''), 'ERR|Duplicate request')
        self.assertEqual(restored.balance(2), 499_900)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_tcp_access_and_nonce(self):
        server = self.start_server()
        _, _, request = self.connect(server)
        self.assertEqual(request('BALANCE'), 'ERR|Login required')
        self.assertTrue(request("LOGIN ' OR 1=1").startswith('ERR|'))
        self.assertTrue(request('LOGIN alice ' + self.passwords['alice']).startswith('OK|'))
        self.assertEqual(request('HISTORY 3'), 'ERR|Access denied')
        self.assertEqual(request('ADMIN USERS'), 'ERR|Access denied')
        nonce = request('NONCE')[3:]
        rid = secrets.token_hex(16)
        command = f'TRANSFER 3 1.00 {rid} {nonce}'
        self.assertTrue(request(command).startswith('OK|'))
        self.assertTrue(request(command).startswith('ERR|'))
        nonce = request('NONCE')[3:]
        self.assertEqual(request(f'TRANSFER 3 1.00 {rid} {nonce}'), 'ERR|Duplicate request')
        self.assertEqual(request('BALANCE'), 'OK|4999.00')

    def test_admin_and_logs(self):
        server = self.start_server()
        _, _, request = self.connect(server)
        with self.assertLogs('bank', level=logging.INFO) as logs:
            self.assertTrue(request('LOGIN admin ' + self.passwords['admin']).startswith('OK|'))
            result = request('ADMIN USERS')
            self.assertTrue(result.startswith('OK|'))
            self.assertNotIn('digest', result)
            self.assertNotIn('salt', result)
            self.assertTrue(request('ADMIN SELECT * FROM users').startswith('ERR|'))
        self.assertNotIn(self.passwords['admin'], '\n'.join(logs.output))

    def test_framing_and_connection_limit(self):
        server = self.start_server(limit=1)
        sock, reader, _ = self.connect(server)
        sock.sendall(b'HE')
        sock.sendall(b'LP\nHELP\n')
        self.assertTrue(reader.readline().startswith(b'OK|'))
        self.assertTrue(reader.readline().startswith(b'OK|'))
        with socket.create_connection(server.server_address, timeout=2) as extra:
            self.assertEqual(extra.recv(100), b'')
        sock.sendall(b'x' * (main.MAX_LINE + 1))
        self.assertEqual(reader.readline(), b'')

    def test_read_deadline(self):
        with patch.object(main, 'READ_TIMEOUT', 0.3):
            server = self.start_server()
            sock, reader, _ = self.connect(server)
            sock.sendall(b'HE')
            self.assertEqual(reader.readline(), b'')


if __name__ == '__main__':
    unittest.main(verbosity=2)
