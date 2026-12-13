from decimal import Decimal, ROUND_HALF_UP
from bank.models.account import validate_amount, utc_now
from bank.external.currency_api import convert
from bank.exceptions import DailyLimitExceededError, InvalidAmountError, CurrencyServiceError

class TransferService:
    def __init__(self, repo, currency_api, clock=utc_now, daily_limit=Decimal('100000'), limit_rates=None):
        self.repo, self.api, self.clock = repo, currency_api, clock
        self.daily_limit = validate_amount(daily_limit)
        # Fixed reference valuation for the daily limit, independent of exchange quotes.
        self.limit_rates = dict(limit_rates if limit_rates is not None else
                                {'RUB': Decimal('1'), 'USD': Decimal('100'), 'EUR': Decimal('110')})

    def transfer(self, sender_id, recipient_id, amount):
        validate_amount(amount)
        if sender_id == recipient_id:
            raise InvalidAmountError('Нельзя переводить на тот же счёт')
        with self.repo.lock:
            source = self.repo.get_account(sender_id)
            target = self.repo.get_account(recipient_id)
            day = self.clock().date()
            source._check_active()
            target._check_active()
            received = convert(self.api, amount, source.currency, target.currency)
            validate_amount(received)
            rate = self.limit_rates.get(source.currency)
            if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= 0:
                raise CurrencyServiceError('Нет корректного курса для дневного лимита')
            rub = (amount * rate).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
            validate_amount(rub)
            used = sum(value for owner, date, value in self.repo.transfers
                       if owner == source.owner_id and date == day)
            if used + rub > self.daily_limit:
                raise DailyLimitExceededError('Превышен дневной лимит')
            before_source, before_target = source.snapshot(), target.snapshot()
            try:
                source.withdraw(amount, kind='transfer_out')
                target.deposit(received, kind='transfer_in')
            except Exception:
                source.restore(before_source)
                target.restore(before_target)
                raise
            self.repo.transfers.append((source.owner_id, day, rub))
            return received
