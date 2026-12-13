import pytest
from bank.models.customer import Customer

@pytest.mark.parametrize('email',['bad','a@b','a b@c.ru','@example.org'])
def test_invalid_email(email):
    with pytest.raises(ValueError,match='Некорректный email'):
        Customer('c','Имя',email)


def test_customer():
    a = Customer('a','Имя','a@example.org')
    b = Customer('b','Имя','b@example.org')
    a.accounts.append('x')
    assert b.accounts == []
    assert a.email == 'a@example.org'
