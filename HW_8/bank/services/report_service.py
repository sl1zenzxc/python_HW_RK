from decimal import Decimal
from bank.external.currency_api import convert

class ReportService:
    def __init__(self, repo, currency_api):
        self.repo, self.api = repo, currency_api

    def statement(self, account_id, start=None, end=None):
        history = self.repo.get_account(account_id).get_history()
        return [t for t in history if (start is None or t.date >= start)
                and (end is None or t.date <= end)]

    def total_balance(self, customer_id, currency='RUB'):
        customer = self.repo.get_customer(customer_id)
        total = Decimal('0.00')
        for account_id in customer.accounts:
            account = self.repo.get_account(account_id)
            account._check_active()
            total += convert(self.api, account.balance, account.currency, currency)
        return total
