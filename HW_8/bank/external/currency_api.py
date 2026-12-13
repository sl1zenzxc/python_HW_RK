from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_HALF_UP
from bank.exceptions import CurrencyServiceError

class CurrencyAPI(ABC):
    @abstractmethod
    def get_rate(self, from_currency: str, to_currency: str) -> Decimal: ...

def convert(api, amount, source, target):
    if source == target:
        return amount
    try:
        rate = api.get_rate(source, target)
        if not isinstance(rate, Decimal) or not rate.is_finite() or rate <= 0:
            raise CurrencyServiceError('Некорректный курс')
        return (amount * rate).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    except CurrencyServiceError:
        raise
    except Exception as exc:
        raise CurrencyServiceError('Ошибка сервиса курсов') from exc
