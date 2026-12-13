import json
from core.module import BankModule
from core.protocols import AuthAPI
from core.utils import uid, now

class Module(BankModule):
    def initialize(self, ctx):
        self.ctx = ctx
        def record(name, e):
            # Не записываем пароль, соль, хеш или произвольные секреты.
            fields = ('user_id','account_id','owner_id','operation_id','from','to','amount','fee','reason','operation','role','ts')
            row = {k: e[k] for k in fields if k in e}
            row.update({'event': name, 'ts': e.get('ts', now())})
            # Запросы тоже сохраняются, включая последующее отклонение.
            with ctx.repo.transaction():
                ctx.repo.table('audit')[uid()] = row
        ctx.bus.subscribe('*', record, priority=-80)
    def audit(self):
        self.ctx.registry.get(AuthAPI).require_admin()
        return json.dumps(list(self.ctx.repo.table('audit').values())[-20:], ensure_ascii=False, indent=2)
    def register_commands(self, ctx):
        ctx.cli.register('audit', self.audit, 'audit — последние 20 событий (admin)')
