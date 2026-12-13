from decimal import Decimal as D
import pytest
from bank.services.account_service import AccountService
from bank.models.account import CreditAccount
from bank.exceptions import AccountFrozenError

def test_lifecycle(repo,customer,clock,funded):
    s=AccountService(repo,clock)
    c=s.open('credit','c1','credit')
    assert isinstance(c,CreditAccount)
    s.freeze('credit')
    with pytest.raises(AccountFrozenError,match='Счёт заблокирован'): s.close('credit')
    s.unfreeze('credit')
    s.close('credit')
    assert 'credit' not in customer.accounts
    with pytest.raises(ValueError,match='нулевым балансом'): s.close('a')
    with pytest.raises(ValueError,match='Неизвестный тип'): s.open('x','c1','other')
    funded.withdraw(D('1000'))
    s.close('a')
    assert 'a' not in customer.accounts
