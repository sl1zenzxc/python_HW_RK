import pytest

@pytest.fixture
def long_text():
    return 'Банк, банк! Клиент открыл счет. Клиент пополнил счет. Банк одобрил перевод.'
