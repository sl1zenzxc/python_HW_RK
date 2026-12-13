from core.module import BankModule
from core.protocols import AccountsAPI, AuthAPI
from core.events import OperationRejected
from core.utils import money, operation, display
import re

class Module(BankModule):
    def initialize(self, ctx):
        self.ctx = ctx

    def transfer(self, source, target, amount):
        ctx = self.ctx
        user = ctx.registry.get(AuthAPI).current()
        api = ctx.registry.get(AccountsAPI)
        a = api.get(source)
        cents = money(amount)
        event = operation(a, cents, user)
        event.update({'from': source, 'to': target, 'fee': 0})
        try:
            if source == target:
                raise OperationRejected('Перевод на тот же счёт запрещён')
            external = target.startswith('ext:')
            if external:
                if not re.fullmatch(r'ext:[a-zA-Z0-9_-]{1,64}', target):
                    raise OperationRejected('Некорректный внешний получатель')
            elif api.get(target, own=False)['currency'] != a['currency']:
                raise OperationRejected('Валюты счетов различаются')
            ctx.bus.publish('transfer.requested', event)
            changes = {source: -cents - event['fee']}
            if not external:
                changes[target] = cents
            event['changes'] = changes
            with ctx.repo.transaction():
                api.apply(changes)
                ctx.bus.publish('transfer.completed', event)
        except OperationRejected as exc:
            with ctx.repo.transaction():
                ctx.bus.publish('transfer.rejected', {**event, 'reason': str(exc)})
            raise
        return f"Перевод выполнен; комиссия {display(event['fee'])} {a['currency']}; ID {event['operation_id']}"

    def register_commands(self, ctx):
        ctx.cli.register('transfer', self.transfer, 'transfer FROM TO AMOUNT (TO: ACCOUNT или ext:partner)')
