class InsufficientFundsError(ValueError): pass
class InvalidAmountError(ValueError): pass
class AccountFrozenError(ValueError): pass
class AccountNotFoundError(LookupError): pass
class DailyLimitExceededError(ValueError): pass
class WithdrawalLimitError(ValueError): pass
class CurrencyServiceError(RuntimeError): pass
