from datetime import datetime, timezone
from decimal import Decimal as D
from dataclasses import dataclass
import pytest
from bank.models.customer import Customer
from bank.repositories.memory_repo import MemoryRepository
from bank.services.account_service import AccountService
from bank.external.currency_api import CurrencyAPI

@dataclass
class Clock:
    value: datetime
    def __call__(self): return self.value

class FixedRates(CurrencyAPI):
    def get_rate(self, from_currency, to_currency):
        rates = {'RUB': D('1'), 'USD': D('100'), 'EUR': D('110')}
        return rates[from_currency] / rates[to_currency]

@pytest.fixture(scope='module')
def rates(): return FixedRates()

@pytest.fixture
def clock(): return Clock(datetime(2026,1,31,12,tzinfo=timezone.utc))

@pytest.fixture
def repo(): return MemoryRepository()

@pytest.fixture
def customer(repo, clock):
    c = repo.add_customer(Customer('c1','Анна Иванова','anna@example.org'))
    s = AccountService(repo, clock)
    s.open('a','c1')
    s.open('b','c1','savings')
    return c

@pytest.fixture
def funded(repo, customer):
    a = repo.get_account('a')
    a.deposit(D('1000'))
    return a
