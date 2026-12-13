from getpass import getpass
from hashlib import scrypt
from hmac import compare_digest
from secrets import token_bytes
import re
from core.module import BankModule
from core.protocols import AuthAPI
from core.events import OperationRejected
from core.utils import uid, now

class Auth:
    def __init__(self, ctx):
        self.ctx = ctx
        self.session = None

    def current(self):
        if self.session is None:
            raise OperationRejected('Сначала войдите в систему')
        return self.ctx.repo.table('users')[self.session]

    def require_admin(self):
        user = self.current()
        if user['role'] != 'admin':
            raise OperationRejected('Требуются права администратора')
        return user

    @staticmethod
    def derive(password, salt):
        return scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()

    def register(self, login, password, role='client'):
        if not re.fullmatch(r'[a-zA-Z0-9_]{3,32}', login):
            raise OperationRejected('Логин: 3–32 латинских буквы, цифры или _')
        if not 8 <= len(password) <= 128:
            raise OperationRejected('Пароль: 8–128 символов')
        users = self.ctx.repo.table('users')
        if any(u['login'].lower() == login.lower() for u in users.values()):
            raise OperationRejected('Логин уже занят')
        salt = token_bytes(16)
        user = {'id': uid(), 'login': login, 'role': role, 'salt': salt.hex(), 'hash': self.derive(password, salt)}
        with self.ctx.repo.transaction():
            users[user['id']] = user
            self.ctx.bus.publish('user.registered', {'user_id': user['id'], 'login': login, 'role': role, 'ts': now()})
        return user['id']

    def login(self, login, password):
        self.session = None
        user = next((u for u in self.ctx.repo.table('users').values() if u['login'].lower() == login.lower()), None)
        if not user or len(password) > 128 or not compare_digest(self.derive(password, bytes.fromhex(user['salt'])), user['hash']):
            raise OperationRejected('Неверный логин или пароль')
        with self.ctx.repo.transaction():
            self.ctx.bus.publish('user.logged_in', {'user_id': user['id'], 'ts': now()})
        self.session = user['id']
        return f"Вход выполнен: {user['login']} ({user['role']})"

    def logout(self):
        self.session = None
        return 'Сессия завершена'

class Module(BankModule):
    def initialize(self, ctx):
        self.auth = Auth(ctx)
        ctx.registry.register(AuthAPI, self.auth)

    def register_commands(self, ctx):
        def register(login):
            password = getpass('Пароль: ')
            if password != getpass('Повторите пароль: '):
                raise OperationRejected('Пароли не совпадают')
            self.auth.register(login, password)
            return 'Клиент зарегистрирован'
        def login(login):
            return self.auth.login(login, getpass('Пароль: '))
        def create_admin(login):
            if any(u['role'] == 'admin' for u in ctx.repo.table('users').values()):
                self.auth.require_admin()
            password = getpass('Пароль администратора: ')
            if password != getpass('Повторите пароль: '):
                raise OperationRejected('Пароли не совпадают')
            self.auth.register(login, password, 'admin')
            return 'Администратор создан'
        ctx.cli.register('register', register, 'register LOGIN')
        ctx.cli.register('login', login, 'login LOGIN')
        ctx.cli.register('logout', self.auth.logout, 'logout')
        # В локальном учебном CLI владелец процесса может инициализировать первого администратора.
        ctx.cli.register('init-admin', create_admin, 'init-admin LOGIN (локальная настройка первого администратора)')
