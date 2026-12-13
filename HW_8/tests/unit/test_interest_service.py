from decimal import Decimal as D
from bank.services.interest_service import InterestService

def test_interest(repo,customer,clock):
    a=repo.get_account('b')
    s=InterestService(repo,clock)
    assert s.accrue('a')==0
    assert s.accrue('b')==0
    a.deposit(D('1000'))
    assert s.accrue('b')==D('10.00')
    assert s.accrue('b')==0
    clock.value=clock.value.replace(month=2,day=1)
    assert s.accrue('b')==D('10.10')
    assert a.balance==D('1020.10')
    assert a.get_history()[-1].type=='interest'
