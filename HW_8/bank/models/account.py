from abc import ABC, abstractmethod
from datetime import datetime, timezone
from decimal import Decimal
from bank.exceptions import (InvalidAmountError, InsufficientFundsError,
                             AccountFrozenError, WithdrawalLimitError)
from bank.models.transaction import Transaction

CENT = Decimal('0.01')

def utc_now():
    return datetime.now(timezone.utc)

def validate_amount(amount):
    if (not isinstance(amount, Decimal) or not amount.is_finite()
            or amount <= 0 or amount != amount.quantize(CENT)):
        raise InvalidAmountError('Сумма должна быть положительной, не более двух знаков')
    return amount

class Account(ABC):
    def __init__(self, account_id, owner_id, currency='RUB', *, clock=utc_now):
        self.account_id = account_id
        self.owner_id = owner_id
        self.currency = currency
        self.clock = clock
        self._balance = Decimal('0.00')
        self.is_frozen = False
        self._history = []

    @property
    def balance(self): return self._balance

    def _check_active(self):
        if self.is_frozen:
            raise AccountFrozenError('Счёт заблокирован')

    def deposit(self, amount, *, kind='deposit'):
        self._check_active()
        validate_amount(amount)
        self._history.append(Transaction(self.clock(), kind, amount))
        self._balance += amount

    def _withdraw(self, amount, floor, kind):
        self._check_active()
        validate_amount(amount)
        if self.balance - amount < floor:
            raise InsufficientFundsError('Недостаточно средств')
        self._history.append(Transaction(self.clock(), kind, -amount))
        self._balance -= amount

    @abstractmethod
    def withdraw(self, amount, *, kind='withdrawal'): ...

    def get_history(self):
        self._check_active()
        return tuple(self._history)

    def snapshot(self): return self._balance, tuple(self._history)

    def restore(self, snapshot):
        self._balance, history = snapshot
        self._history = list(history)

class DebitAccount(Account):
    def withdraw(self, amount, *, kind='withdrawal'):
        self._withdraw(amount, Decimal('0'), kind)

class SavingsAccount(DebitAccount):
    def __init__(self, *args, annual_rate=Decimal('0.12'), **kwargs):
        super().__init__(*args, **kwargs)
        if not annual_rate.is_finite() or annual_rate < 0:
            raise InvalidAmountError('Некорректная процентная ставка')
        self.annual_rate = annual_rate

    def withdraw(self, amount, *, kind='withdrawal'):
        self._check_active()
        validate_amount(amount)
        now = self.clock()
        count = sum(t.amount < 0 and (t.date.year,t.date.month)==(now.year,now.month)
                    for t in self._history)
        if count >= 3:
            raise WithdrawalLimitError('Не более 3 снятий в месяц')
        super().withdraw(amount, kind=kind)

class CreditAccount(Account):
    def __init__(self, *args, credit_limit=Decimal('10000'), **kwargs):
        super().__init__(*args, **kwargs)
        self.credit_limit = validate_amount(credit_limit)

    def withdraw(self, amount, *, kind='withdrawal'):
        self._withdraw(amount, -self.credit_limit, kind)
