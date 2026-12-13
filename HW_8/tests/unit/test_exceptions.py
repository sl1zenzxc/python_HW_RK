import pytest
from bank import exceptions as e

@pytest.mark.parametrize('cls',[e.InsufficientFundsError,e.InvalidAmountError,e.AccountFrozenError,e.AccountNotFoundError,e.DailyLimitExceededError,e.WithdrawalLimitError,e.CurrencyServiceError])
def test_message(cls):
    with pytest.raises(cls,match='проверка'): raise cls('проверка')
