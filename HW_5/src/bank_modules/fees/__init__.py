from decimal import Decimal, ROUND_HALF_UP
from core.module import BankModule

class Module(BankModule):
    def initialize(self, ctx):
        percent = Decimal(str(ctx.config.get('fees', {}).get('percent', '1')))
        if not percent.is_finite() or not 0 <= percent <= 100:
            raise ValueError('Комиссия должна быть от 0 до 100 процентов')
        def calculate(_, e):
            e['fee'] = int((Decimal(e['amount']) * percent / 100).quantize(Decimal('1'), rounding=ROUND_HALF_UP))
        def charged(_, e):
            if e['fee']:
                ctx.bus.publish('fee.charged', {'operation_id': e['operation_id'], 'account_id': e['from'], 'fee': e['fee'], 'currency': e['currency'], 'ts': e['ts']})
        ctx.bus.subscribe('transfer.requested', calculate, priority=20)
        ctx.bus.subscribe('transfer.completed', charged, priority=20)
