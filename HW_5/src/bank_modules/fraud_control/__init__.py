from core.module import BankModule
from core.events import OperationRejected
from core.utils import money

class Module(BankModule):
    def initialize(self, ctx):
        threshold = money(ctx.config.get('fraud', {}).get('threshold', '50000'))
        def check(name, e):
            if e['amount'] >= threshold:
                reason = 'Сумма достигла порога антифрода'
                with ctx.repo.transaction():
                    ctx.bus.publish('fraud.detected', {'user_id': e['user_id'], 'operation': name, 'reason': reason, 'ts': e['ts']})
                raise OperationRejected(reason)
        def login(_, e):
            ctx.repo.table('last_login')[e['user_id']] = e['ts']
        ctx.bus.subscribe('user.logged_in', login)
        for name in ('deposit.requested', 'withdrawal.requested', 'transfer.requested'):
            ctx.bus.subscribe(name, check, priority=-10)
