import logging
from core.module import BankModule

class Module(BankModule):
    def initialize(self, ctx):
        channels = ctx.config.get('notifications', {}).get('channels', ['log'])
        log = logging.getLogger('bank.events')
        events = ('user.registered','user.logged_in','account.opened','account.closed','money.deposited','money.withdrawn','transfer.completed','transfer.rejected','fraud.detected','operation.reversed','fee.charged')
        def notify(name, e):
            details = e.get('operation_id', e.get('account_id', e.get('user_id', '')))
            message = f'{name}: {details}'
            if 'log' in channels:
                log.info('%s', message)
            for ch in ('email','sms'):
                if ch in channels:
                    print(f'[{ch.upper()} demo] {message}')
        for name in events:
            ctx.bus.subscribe(name, notify, priority=100)
