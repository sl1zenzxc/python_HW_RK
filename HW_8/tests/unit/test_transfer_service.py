from decimal import Decimal as D
from unittest.mock import Mock,patch
import pytest
from bank.external.currency_api import CurrencyAPI
from bank.services.account_service import AccountService
from bank.services.transfer_service import TransferService
from bank.exceptions import (CurrencyServiceError,DailyLimitExceededError,InvalidAmountError,InsufficientFundsError,AccountFrozenError)

def test_same_currency(repo,funded,clock):
    api=Mock(spec=CurrencyAPI)
    service=TransferService(repo,api,clock)
    assert service.transfer('a','b',D('100'))==D('100')
    api.get_rate.assert_not_called()
    assert funded.balance==D('900') and repo.get_account('b').balance==D('100')


def test_cross_currency(repo,funded,clock):
    AccountService(repo,clock).open('usd','c1',currency='USD')
    api=Mock(spec=CurrencyAPI)
    api.get_rate.return_value=D('0.01')
    s=TransferService(repo,api,clock)
    assert s.transfer('a','usd',D('100'))==D('1.00')
    api.get_rate.assert_called_once_with('RUB','USD')
    assert repo.get_account('usd').balance==D('1.00')


def test_currency_failure(repo,funded,clock):
    target=AccountService(repo,clock).open('usd','c1',currency='USD')
    api=Mock(spec=CurrencyAPI)
    api.get_rate.side_effect=CurrencyServiceError('Курс недоступен')
    before=funded.snapshot(),target.snapshot()
    with pytest.raises(CurrencyServiceError,match='Курс недоступен'):
        TransferService(repo,api,clock).transfer('a','usd',D('100'))
    assert (funded.snapshot(),target.snapshot())==before and not repo.transfers


def test_rollback(repo,customer,clock,rates):
    source=repo.get_account('b')
    source.deposit(D('1000'))
    target=repo.get_account('a')
    before=source.snapshot(),target.snapshot()
    original=target.deposit
    def fail_after_deposit(*args,**kwargs):
        original(*args,**kwargs)
        raise RuntimeError('Сбой зачисления')
    with patch.object(target,'deposit',side_effect=fail_after_deposit):
        with pytest.raises(RuntimeError,match='Сбой зачисления'):
            TransferService(repo,rates,clock).transfer('b','a',D('100'))
    assert (source.snapshot(),target.snapshot())==before and not repo.transfers
    for _ in range(3): source.withdraw(D('1'))


def test_daily_limit_per_customer(repo,funded,clock,rates):
    s=TransferService(repo,rates,clock,daily_limit=D('100'))
    s.transfer('a','b',D('100'))
    with pytest.raises(DailyLimitExceededError,match='Превышен дневной лимит'):
        s.transfer('b','a',D('0.01'))
    clock.value=clock.value.replace(month=2,day=1)
    s.transfer('a','b',D('100'))
    assert repo.get_account('b').balance==D('200')


def test_reverse_currency_limit(repo,funded,clock,rates):
    a=AccountService(repo,clock).open('usd','c1',currency='USD')
    b=AccountService(repo,clock).open('usd2','c1',currency='USD')
    a.deposit(D('10'))
    s=TransferService(repo,rates,clock,daily_limit=D('200'))
    s.transfer('usd','a',D('1'))
    s.transfer('usd','usd2',D('1'))
    assert b.balance==D('1')
    with pytest.raises(DailyLimitExceededError,match='Превышен дневной лимит'): s.transfer('usd','a',D('0.01'))


def test_rejections(repo,funded,clock,rates):
    s=TransferService(repo,rates,clock)
    with pytest.raises(InvalidAmountError,match='тот же счёт'): s.transfer('a','a',D('1'))
    with pytest.raises(InsufficientFundsError,match='Недостаточно средств'): s.transfer('a','b',D('1000.01'))
    repo.get_account('b').is_frozen=True
    with pytest.raises(AccountFrozenError,match='Счёт заблокирован'): s.transfer('a','b',D('1'))
    assert funded.balance==D('1000')


def test_same_foreign_currency_no_quote(repo,customer,clock):
    a=AccountService(repo,clock).open('usd','c1',currency='USD')
    b=AccountService(repo,clock).open('usd2','c1',currency='USD')
    a.deposit(D('10'))
    api=Mock(spec=CurrencyAPI)
    TransferService(repo,api,clock).transfer('usd','usd2',D('2'))
    api.get_rate.assert_not_called()
    assert b.balance==D('2')


def test_missing_reference_rate(repo,funded,clock,rates):
    with pytest.raises(CurrencyServiceError,match='Нет корректного курса'):
        TransferService(repo,rates,clock,limit_rates={}).transfer('a','b',D('1'))
