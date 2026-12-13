from decimal import Decimal as D
from bank.services.report_service import ReportService
from bank.services.account_service import AccountService

def test_reports(repo,funded,rates,clock):
    a=AccountService(repo,clock).open('usd','c1',currency='USD')
    a.deposit(D('5'))
    start=clock()
    clock.value=clock.value.replace(month=2,day=1)
    funded.withdraw(D('100'))
    s=ReportService(repo,rates)
    assert len(s.statement('a'))==2
    assert len(s.statement('a',start=start,end=start))==1
    assert len(s.statement('a',start=clock()))==1
    assert s.total_balance('c1')==D('1400')
    assert s.total_balance('c1','USD')==D('14.00')
