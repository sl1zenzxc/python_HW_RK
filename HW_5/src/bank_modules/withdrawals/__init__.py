from core.module import BankModule
from core.protocols import AccountsAPI, AuthAPI
from core.utils import money, operation, display

class Module(BankModule):
    def initialize(self, ctx):
        self.ctx = ctx

    def execute(self, key, amount):
        ctx = self.ctx
        user = ctx.registry.get(AuthAPI).current()
        api = ctx.registry.get(AccountsAPI)
        a = api.get(key)
        cents = money(amount)
        event = operation(a, cents, user)
        ctx.bus.publish('withdrawal.requested', event)
        event['changes'] = {key: -1 * cents}
        with ctx.repo.transaction():
            api.apply(event['changes'])
            ctx.bus.publish('money.withdrawn', event)
        return f"Баланс: {display(api.get(key)['balance'])} {a['currency']}"

    def register_commands(self, ctx):
        ctx.cli.register('withdraw', self.execute, 'withdraw ACCOUNT AMOUNT')
