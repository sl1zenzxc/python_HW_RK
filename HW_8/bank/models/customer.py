from dataclasses import dataclass, field
import re

@dataclass
class Customer:
    id: str
    full_name: str
    email: str
    accounts: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not re.fullmatch(r'[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+', self.email):
            raise ValueError('Некорректный email')
