from decimal import Decimal as D
import pytest
from bank.models.account import DebitAccount, SavingsAccount, CreditAccount, validate_amount, utc_now
from bank.exceptions import InvalidAmountError, InsufficientFundsError, AccountFrozenError, WithdrawalLimitError

@pytest.mark.parametrize('amount',[D('0'),D('-1'),D('0.001'),D('NaN'),D('Infinity'),1,1.5])
def test_invalid_amount(amount):
    with pytest.raises(InvalidAmountError, match='Сумма должна'):
        validate_amount(amount)

@pytest.mark.parametrize('amount,success',[(D('1000'),True),(D('1000.01'),False)])
def test_debit_boundary(funded,amount,success):
    if success:
        funded.withdraw(amount)
        assert funded.balance == 0
        assert funded.get_history()[-1].amount == -amount
    else:
        with pytest.raises(InsufficientFundsError,match='Недостаточно средств'):
            funded.withdraw(amount)
        assert funded.balance == D('1000')

@pytest.mark.parametrize('amount,success',[(D('10000'),True),(D('10000.01'),False)])
def test_credit_boundary(clock,amount,success):
    account = CreditAccount('c','u',clock=clock)
    if success:
        account.withdraw(amount)
        assert account.balance == -amount
    else:
        with pytest.raises(InsufficientFundsError,match='Недостаточно средств'):
            account.withdraw(amount)
        assert account.balance == 0

@pytest.mark.parametrize('method',['deposit','withdraw','get_history'])
def test_frozen(funded,method):
    funded.is_frozen = True
    with pytest.raises(AccountFrozenError,match='Счёт заблокирован'):
        getattr(funded,method)(*(() if method=='get_history' else (D('1'),)))

@pytest.mark.parametrize('method',['deposit','withdraw'])
def test_invalid_operation(funded,method):
    with pytest.raises(InvalidAmountError,match='Сумма должна'):
        getattr(funded,method)(D('0'))
    assert funded.balance == D('1000')


def test_savings_month(repo,customer,clock):
    a = repo.get_account('b')
    a.deposit(D('100'))
    for _ in range(3): a.withdraw(D('1'))
    with pytest.raises(WithdrawalLimitError, match='Не более 3 снятий'):
        a.withdraw(D('1'))
    clock.value = clock.value.replace(month=2,day=1)
    a.withdraw(D('1'))
    assert a.balance == D('96')


def test_bad_rate(clock):
    with pytest.raises(InvalidAmountError,match='Некорректная процентная ставка'):
        SavingsAccount('s','u',annual_rate=D('-1'),clock=clock)


def test_default_clock():
    account = DebitAccount('a','b')
    account.deposit(D('1'))
    assert account.get_history()[0].date <= utc_now()
