from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

@dataclass(frozen=True)
class Transaction:
    date: datetime
    type: str
    amount: Decimal
    status: str = 'completed'
