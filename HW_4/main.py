"""Local educational banking server (TCP, one UTF-8 line per request)."""
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import socketserver
import sqlite3
import threading
import time
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

LOG = logging.getLogger('bank')
MAX_AMOUNT = 100_000_000_000  # cents
MAX_LINE = 4096
READ_TIMEOUT = 30
LOGIN_LIMIT = 5
LOGIN_WINDOW = 60
ACCOUNTS = ((1, 'admin', 'admin', 100_000_000),
            (2, 'alice', 'user', 500_000), (3, 'bob', 'user', 10_000))


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1,
                          maxmem=64 * 1024 * 1024, dklen=32)


def amount_cents(raw):
    if not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,2})?', raw):
        raise ValueError('Invalid amount')
    whole, _, fraction = raw.partition('.')
    cents = int(whole) * 100 + int(fraction.ljust(2, '0'))
    if not 0 < cents <= MAX_AMOUNT:
        raise ValueError('Invalid amount')
    return cents


def money(cents):
    return f'{cents // 100}.{cents % 100:02d}'


class Bank:
    def __init__(self, path, passwords):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path.touch(mode=0o600, exist_ok=True)
        self.path.chmod(0o600)
        with self.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY, login TEXT UNIQUE NOT NULL,
                    role TEXT NOT NULL, salt BLOB NOT NULL, digest BLOB NOT NULL,
                    balance INTEGER NOT NULL CHECK(balance >= 0));
                CREATE TABLE IF NOT EXISTS transfers (
                    id INTEGER PRIMARY KEY, sender INTEGER REFERENCES users(id),
                    recipient INTEGER REFERENCES users(id), amount INTEGER NOT NULL CHECK(amount > 0),
                    request_id TEXT NOT NULL, comment TEXT NOT NULL, ts TEXT NOT NULL,
                    UNIQUE(sender, request_id));
            ''')
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM users LIMIT 1').fetchone():
                for uid, login, role, balance in ACCOUNTS:
                    password = passwords.get(login, '')
                    if len(password) < 16:
                        raise ValueError('Initial passwords must be configured')
                    salt = secrets.token_bytes(16)
                    db.execute('INSERT INTO users VALUES (?, ?, ?, ?, ?, ?)',
                               (uid, login, role, salt, password_hash(password, salt), balance))
            db.commit()
        self.attempts = {}
        self.lock = threading.Lock()
        self.hash_slots = threading.BoundedSemaphore(2)
        self.dummy_salt = secrets.token_bytes(16)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys = ON')
        try:
            yield db
        finally:
            db.close()  # rolls back unfinished transactions

    def login(self, ip, login, password):
        now = time.monotonic()
        with self.lock:
            for key, times in list(self.attempts.items()):
                while times and now - times[0] >= LOGIN_WINDOW:
                    times.popleft()
                if not times:
                    del self.attempts[key]
            keys = [('ip', ip), ('account', login)]
            if any(len(self.attempts.get(k, ())) >= LOGIN_LIMIT for k in keys):
                LOG.warning('login rate limited')
                return None, 'ERR|Too many attempts'
            if len(self.attempts) >= 4096:
                return None, 'ERR|Too many attempts'
            for key in keys:
                self.attempts.setdefault(key, deque()).append(now)
        if not self.hash_slots.acquire(blocking=False):
            return None, 'ERR|Server busy'
        try:
            with self.db() as db:
                row = db.execute('SELECT * FROM users WHERE login = ?', (login,)).fetchone()
            digest = password_hash(password, row['salt'] if row else self.dummy_salt)
            if row and hmac.compare_digest(digest, row['digest']):
                LOG.info('login succeeded uid=%d', row['id'])
                return (row['id'], row['role']), f"OK|{row['login']}|role={row['role']}"
            LOG.warning('login failed')
            return None, 'ERR|Invalid credentials'
        finally:
            self.hash_slots.release()

    def balance(self, uid):
        with self.db() as db:
            return db.execute('SELECT balance FROM users WHERE id = ?', (uid,)).fetchone()[0]

    def transfer(self, sender, recipient, amount, request_id, comment):
        if sender == recipient or not 0 < amount <= MAX_AMOUNT:
            return 'ERR|Invalid transfer'
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM transfers WHERE sender=? AND request_id=?',
                          (sender, request_id)).fetchone():
                return 'ERR|Duplicate request'
            if not db.execute('SELECT 1 FROM users WHERE id=?', (recipient,)).fetchone():
                return 'ERR|Recipient not found'
            debit = db.execute('UPDATE users SET balance=balance-? WHERE id=? AND balance>=?',
                               (amount, sender, amount))
            if debit.rowcount != 1:
                return 'ERR|Insufficient funds'
            db.execute('UPDATE users SET balance=balance+? WHERE id=?', (amount, recipient))
            tx = db.execute('INSERT INTO transfers(sender,recipient,amount,request_id,comment,ts) '
                            'VALUES (?,?,?,?,?,?)', (sender, recipient, amount, request_id, comment,
                            datetime.now(timezone.utc).isoformat()))
            balance = db.execute('SELECT balance FROM users WHERE id=?', (sender,)).fetchone()[0]
            db.commit()
            LOG.info('transfer completed uid=%d tx=%d', sender, tx.lastrowid)
            return f'OK|Transfer completed|tx={tx.lastrowid}|balance={money(balance)}'

    def history(self, uid):
        with self.db() as db:
            rows = db.execute('SELECT id,sender,recipient,amount,comment,ts FROM transfers '
                              'WHERE sender=? OR recipient=? ORDER BY id DESC LIMIT 100', (uid, uid))
            return [dict(row) for row in rows]

    def admin(self, arg):
        with self.db() as db:
            if arg == 'USERS':
                rows = db.execute('SELECT id,login,role,balance FROM users')
                return 'OK|' + json.dumps([dict(row) for row in rows])
            if arg == 'STATS':
                count = db.execute('SELECT COUNT(*) FROM transfers').fetchone()[0]
                return 'OK|' + json.dumps({'transfers': count})
        return 'ERR|Allowed: ADMIN USERS or ADMIN STATS'


class Session(socketserver.BaseRequestHandler):
    def send(self, line):
        self.request.settimeout(5)
        self.request.sendall((line + '\n').encode())

    def read_line(self):
        deadline = time.monotonic() + READ_TIMEOUT
        while True:
            if b'\n' in self.buffer:
                line, self.buffer = self.buffer.split(b'\n', 1)
                if len(line) > MAX_LINE:
                    raise ValueError('line too long')
                return line.decode('utf-8').strip()
            if len(self.buffer) > MAX_LINE:
                raise ValueError('line too long')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('read deadline')
            self.request.settimeout(remaining)
            chunk = self.request.recv(1024)
            if not chunk:
                return None
            self.buffer += chunk

    def handle(self):
        self.buffer = b''
        self.user = None
        self.nonce = None
        self.commands = deque()
        LOG.info('connection opened')
        try:
            self.send('BANK SERVER READY')
            while True:
                line = self.read_line()
                if line is None:
                    break
                now = time.monotonic()
                while self.commands and now - self.commands[0] >= 60:
                    self.commands.popleft()
                if len(self.commands) >= 120:
                    self.send('ERR|Command limit')
                    break
                self.commands.append(now)
                if line.upper() == 'QUIT':
                    self.send('BYE')
                    break
                try:
                    answer = self.dispatch(line)
                except ValueError:
                    answer = 'ERR|Invalid arguments'
                except sqlite3.Error:
                    LOG.error('database operation failed')
                    answer = 'ERR|Database operation failed'
                if answer.startswith('ERR|'):
                    LOG.warning('command rejected')
                self.send(answer)
        except (OSError, ValueError):
            LOG.warning('connection closed: invalid input or timeout')
        finally:
            LOG.info('connection closed')

    def dispatch(self, line):
        cmd, _, arg = line.partition(' ')
        cmd = cmd.upper()
        bank = self.server.bank
        if cmd == 'HELP':
            return 'OK|LOGIN BALANCE NONCE TRANSFER HISTORY ADMIN QUIT'
        if cmd == 'LOGIN':
            self.user = self.nonce = None
            login, _, password = arg.partition(' ')
            if not re.fullmatch(r'[a-zA-Z0-9_]{1,32}', login) or not 1 <= len(password) <= 128:
                return 'ERR|Invalid credentials'
            self.user, result = bank.login(self.client_address[0], login, password)
            return result
        if self.user is None:
            return 'ERR|Login required'
        uid, role = self.user
        if cmd == 'BALANCE' and not arg:
            return 'OK|' + money(bank.balance(uid))
        if cmd == 'NONCE' and not arg:
            self.nonce = secrets.token_hex(32)
            return 'OK|' + self.nonce
        if cmd == 'TRANSFER':
            nonce, self.nonce = self.nonce, None
            fields = arg.split(maxsplit=4)
            if len(fields) < 4:
                return 'ERR|Format: TRANSFER recipient amount request_id nonce [comment]'
            recipient, raw, request_id, supplied = fields[:4]
            comment = fields[4] if len(fields) == 5 else ''
            if (not nonce or not re.fullmatch(r'[0-9a-f]{64}', supplied)
                    or not hmac.compare_digest(nonce, supplied)
                    or not re.fullmatch(r'[0-9a-f]{32}', request_id)):
                return 'ERR|Invalid nonce or request id'
            if not re.fullmatch(r'[0-9]{1,9}', recipient) or len(comment) > 256:
                return 'ERR|Invalid arguments'
            return bank.transfer(uid, int(recipient), amount_cents(raw), request_id, comment)
        if cmd == 'HISTORY':
            if arg and not re.fullmatch(r'[0-9]{1,9}', arg):
                return 'ERR|Invalid user id'
            target = int(arg) if arg else uid
            if target != uid and role != 'admin':
                return 'ERR|Access denied'
            return 'OK|' + json.dumps(bank.history(target), ensure_ascii=False)
        if cmd == 'ADMIN':
            return bank.admin(arg.upper()) if role == 'admin' else 'ERR|Access denied'
        return 'ERR|Unknown command'


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 32

    def __init__(self, address, bank, limit=16):
        self.bank = bank
        self.slots = threading.BoundedSemaphore(limit)
        super().__init__(address, Session)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            LOG.warning('connection limit reached')
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    os.umask(0o077)
    passwords = {login: os.environ.get('BANK_' + login.upper() + '_PASSWORD', '')
                 for _, login, _, _ in ACCOUNTS}
    bank = Bank(os.environ.get('BANK_DB', 'data/bank.sqlite3'), passwords)
    with Server((os.environ.get('BANK_HOST', '127.0.0.1'), 9999), bank) as server:
        LOG.info('bank server started')
        server.serve_forever()


if __name__ == '__main__':
    main()
