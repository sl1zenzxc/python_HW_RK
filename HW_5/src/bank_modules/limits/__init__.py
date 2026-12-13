from core.module import BankModule
from core.events import OperationRejected
from core.utils import money

class Module(BankModule):
    def initialize(self, ctx):
        cfg = ctx.config.get('limits', {})
        daily, monthly = money(cfg.get('daily', '100000')), money(cfg.get('monthly', '300000'))
        def check(_, e):
            rows = ctx.repo.table('limit_usage').values()
            day, month = e['ts'][:10], e['ts'][:7]
            relevant = [r for r in rows if r['account_id'] == e['account_id']]
            if sum(r['amount'] for r in relevant if r['ts'][:10] == day) + e['amount'] > daily:
                raise OperationRejected('Превышен дневной лимит')
            if sum(r['amount'] for r in relevant if r['ts'][:7] == month) + e['amount'] > monthly:
                raise OperationRejected('Превышен месячный лимит')
        def record(_, e):
            ctx.repo.table('limit_usage')[e['operation_id']] = {k:e[k] for k in ('account_id','amount','ts')}
        for name in ('deposit.requested', 'withdrawal.requested', 'transfer.requested'):
            ctx.bus.subscribe(name, check, priority=-20)
        for name in ('money.deposited','money.withdrawn','transfer.completed'):
            ctx.bus.subscribe(name, record)
