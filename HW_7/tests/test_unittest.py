import unittest
from text_utils import is_palindrome

class TestPalindrome(unittest.TestCase):
    def test_word(self): self.assertTrue(is_palindrome('топот'))
    def test_phrase(self): self.assertTrue(is_palindrome('А роза упала на лапу Азора!'))
    def test_false(self): self.assertFalse(is_palindrome('Python'))
    def test_empty(self): self.assertTrue(is_palindrome(''))
    def test_case(self): self.assertTrue(is_palindrome('RaDaR'))
