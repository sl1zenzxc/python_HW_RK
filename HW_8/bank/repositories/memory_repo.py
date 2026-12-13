from threading import RLock
from bank.exceptions import AccountNotFoundError

class MemoryRepository:
    def __init__(self):
        self.customers = {}
        self.accounts = {}
        self.transfers = []
        self.lock = RLock()

    def add_customer(self, customer):
        if customer.id in self.customers:
            raise ValueError('Клиент уже существует')
        self.customers[customer.id] = customer
        return customer

    def get_customer(self, customer_id):
        return self.customers[customer_id]

    def add_account(self, account):
        if account.account_id in self.accounts:
            raise ValueError('Счёт уже существует')
        customer = self.get_customer(account.owner_id)
        self.accounts[account.account_id] = account
        customer.accounts.append(account.account_id)
        return account

    def get_account(self, account_id):
        if account_id not in self.accounts:
            raise AccountNotFoundError('Счёт не найден')
        return self.accounts[account_id]

    def remove_account(self, account_id):
        account = self.get_account(account_id)
        self.get_customer(account.owner_id).accounts.remove(account_id)
        del self.accounts[account_id]
