from decimal import Decimal as D
from unittest.mock import Mock
import pytest
from bank.external.currency_api import CurrencyAPI,convert
from bank.exceptions import CurrencyServiceError

def test_rates(rates):
    assert convert(rates,D('100'),'RUB','USD')==D('1.00')
    assert convert(rates,D('2'),'RUB','RUB')==D('2')

@pytest.mark.parametrize('rate',[D('0'),D('NaN'),D('-2'),1])
def test_invalid_rate(rate):
    api=Mock(spec=CurrencyAPI)
    api.get_rate.return_value=rate
    with pytest.raises(CurrencyServiceError,match='Некорректный курс'): convert(api,D('1'),'RUB','USD')


def test_network_error():
    api=Mock(spec=CurrencyAPI)
    api.get_rate.side_effect=TimeoutError()
    with pytest.raises(CurrencyServiceError,match='Ошибка сервиса курсов'): convert(api,D('1'),'RUB','USD')
