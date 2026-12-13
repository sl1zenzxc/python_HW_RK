from decimal import Decimal as D
from dataclasses import FrozenInstanceError
import pytest
from bank.models.transaction import Transaction

def test_transaction(clock):
    t = Transaction(clock(),'deposit',D('10'))
    assert (t.date,t.type,t.amount,t.status)==(clock(),'deposit',D('10'),'completed')
    with pytest.raises(FrozenInstanceError): t.amount=D('20')
