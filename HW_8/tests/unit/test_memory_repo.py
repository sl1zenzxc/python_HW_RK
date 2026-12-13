import pytest
from bank.exceptions import AccountNotFoundError

def test_empty(repo):
    assert repo.accounts == {} and repo.customers == {}
    with pytest.raises(AccountNotFoundError,match='Счёт не найден'):
        repo.get_account('missing')


def test_repo(repo,customer):
    assert repo.get_customer('c1') is customer
    with pytest.raises(ValueError,match='Клиент уже существует'): repo.add_customer(customer)
    with pytest.raises(ValueError,match='Счёт уже существует'): repo.add_account(repo.get_account('a'))
    repo.remove_account('b')
    assert customer.accounts == ['a']
    with pytest.raises(AccountNotFoundError,match='Счёт не найден'): repo.get_account('b')
