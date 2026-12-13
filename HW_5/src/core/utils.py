from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import uuid4
import re
from .events import OperationRejected


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return uuid4().hex


def money(value):
    text = str(value)
    if not re.fullmatch(r'[0-9]{1,10}(?:\.[0-9]{1,2})?', text):
        raise OperationRejected('Сумма должна быть положительным числом с максимум двумя знаками после точки')
    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise OperationRejected('Некорректная сумма') from exc
    if not 0 < amount <= 1_000_000_000:
        raise OperationRejected('Сумма вне диапазона')
    return int(amount * 100)


def display(cents):
    return f'{Decimal(cents) / 100:.2f}'


def operation(account, amount, user):
    return {'operation_id': uid(), 'account_id': account['id'], 'amount': amount,
            'currency': account['currency'], 'user_id': user['id'], 'ts': now()}
