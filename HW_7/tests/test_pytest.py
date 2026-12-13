from datetime import datetime
from unittest.mock import patch
import pytest
import requests
import text_utils as t

@pytest.mark.parametrize('text,expected', [('топот',True),('А роза упала на лапу Азора!',True),('Python',False),('',True),('RaDaR',True)])
def test_palindrome(text, expected):
    assert t.is_palindrome(text) is expected

@pytest.mark.parametrize('text,expected', [('кот кот пес',{'кот':2,'пес':1}),('Банк, БАНК!',{'банк':2}),('',{}),('!?',{})])
def test_word_count(text, expected):
    assert t.word_count(text) == expected

def test_wrong_type():
    with pytest.raises(TypeError, match='Ожидается строка'):
        t.word_count(123)

def test_long_counts(long_text):
    assert t.word_count(long_text)['банк'] == 3
    assert t.word_count(long_text)['клиент'] == 2

def test_long_total(long_text):
    assert sum(t.word_count(long_text).values()) == 11

@pytest.mark.parametrize('hour,expected', [(0,'Доброе утро'),(11,'Доброе утро'),(12,'Добрый день'),(17,'Добрый день'),(18,'Добрый вечер'),(23,'Добрый вечер')])
def test_greeting(hour, expected):
    with patch('text_utils.datetime') as clock:
        clock.now.return_value = datetime(2026,1,1,hour)
        assert t.greeting() == expected

@patch('text_utils.requests.get')
def test_quote(get):
    get.return_value.json.return_value = {'text':'Учиться полезно'}
    assert t.get_quote() == 'Учиться полезно'
    get.assert_called_once_with('https://api.example.com/quote')
    get.return_value.raise_for_status.assert_called_once_with()

@patch('text_utils.requests.get')
def test_quote_error(get):
    get.return_value.raise_for_status.side_effect = requests.HTTPError('503')
    with pytest.raises(requests.HTTPError, match='503'):
        t.get_quote()
    get.return_value.json.assert_not_called()

@pytest.mark.parametrize('text,expected', [('hello world','Hello World'),('БАНК клиент','Банк Клиент'),('', ''),('  one\tTWO  ','  One\tTwo  '),('one\ntwo','One\nTwo')])
def test_capitalize_words(text, expected):
    assert t.capitalize_words(text) == expected
