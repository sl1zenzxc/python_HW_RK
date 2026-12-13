from core.module import BankModule
from core.protocols import AuthAPI
from core.utils import money

class Module(BankModule):
    def initialize(self, ctx):
        self.ctx = ctx
        step = money(ctx.config.get('bonus', {}).get('step', '100'))
        def award(_, e):
            ctx.repo.table('bonus_awards')[e['operation_id']] = {'user_id': e['user_id'], 'points': e['amount'] // step}
        def reverse(_, e):
            ctx.repo.table('bonus_awards').pop(e['operation_id'], None)
        ctx.bus.subscribe('money.deposited', award)
        ctx.bus.subscribe('transfer.completed', award)
        ctx.bus.subscribe('operation.reversed', reverse)
    def points(self):
        user = self.ctx.registry.get(AuthAPI).current()
        return sum(r['points'] for r in self.ctx.repo.table('bonus_awards').values() if r['user_id'] == user['id'])
    def register_commands(self, ctx):
        ctx.cli.register('points', self.points, 'points — бонусные баллы')
