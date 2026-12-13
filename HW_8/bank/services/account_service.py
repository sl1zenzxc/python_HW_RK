from bank.models.account import DebitAccount, SavingsAccount, CreditAccount, utc_now

class AccountService:
    def __init__(self, repo, clock=utc_now):
        self.repo, self.clock = repo, clock

    def open(self, account_id, owner_id, kind='debit', currency='RUB', **options):
        types = {'debit': DebitAccount, 'savings': SavingsAccount, 'credit': CreditAccount}
        if kind not in types:
            raise ValueError('Неизвестный тип счёта')
        with self.repo.lock:
            return self.repo.add_account(types[kind](account_id, owner_id, currency, clock=self.clock, **options))

    def freeze(self, account_id):
        self.repo.get_account(account_id).is_frozen = True

    def unfreeze(self, account_id):
        self.repo.get_account(account_id).is_frozen = False

    def close(self, account_id):
        with self.repo.lock:
            account = self.repo.get_account(account_id)
            account._check_active()
            if account.balance != 0:
                raise ValueError('Закрыть можно только счёт с нулевым балансом')
            self.repo.remove_account(account_id)
