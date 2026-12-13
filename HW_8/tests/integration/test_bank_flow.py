from decimal import Decimal as D
import pytest
from bank.models.customer import Customer
from bank.services.account_service import AccountService
from bank.services.transfer_service import TransferService
from bank.services.interest_service import InterestService
from bank.services.report_service import ReportService

@pytest.mark.integration
def test_bank_flow(repo,clock,rates):
    repo.add_customer(Customer('alice','Алиса','alice@example.org'))
    repo.add_customer(Customer('bob','Боб','bob@example.org'))
    service=AccountService(repo,clock)
    a=service.open('a','alice')
    b=service.open('b','alice','savings')
    c=service.open('c','alice','credit')
    d=service.open('d','bob',currency='USD')
    a.deposit(D('10000'))
    tr=TransferService(repo,rates,clock)
    tr.transfer('a','b',D('2000'))
    tr.transfer('a','d',D('500'))
    tr.transfer('c','a',D('1000'))
    interest=InterestService(repo,clock)
    assert interest.accrue('b')==D('20')
    report=ReportService(repo,rates)
    assert (a.balance,b.balance,c.balance,d.balance)==(D('8500'),D('2020'),D('-1000'),D('5'))
    assert report.total_balance('alice')==D('9520')
    assert report.total_balance('bob')==D('500')
    assert len(report.statement('a'))==4
