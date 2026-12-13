from decimal import Decimal, ROUND_HALF_UP
from bank.models.account import SavingsAccount, utc_now

class InterestService:
    def __init__(self, repo, clock=utc_now):
        self.repo, self.clock = repo, clock

    def accrue(self, account_id):
        with self.repo.lock:
            account = self.repo.get_account(account_id)
            account._check_active()
            if not isinstance(account, SavingsAccount):
                return Decimal('0.00')
            now = self.clock()
            if any(t.type == 'interest' and (t.date.year,t.date.month)==(now.year,now.month)
                   for t in account.get_history()):
                return Decimal('0.00')
            amount = (account.balance * account.annual_rate / 12).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            if amount > 0:
                account.deposit(amount, kind='interest')
            return amount
