import csv
import json
from datetime import date
from pathlib import Path
from core.module import BankModule
from core.protocols import AccountsAPI, AuthAPI
from core.events import OperationRejected
from core.utils import now, uid, display

class Module(BankModule):
    def initialize(self, ctx):
        self.ctx = ctx
        def record(name, e):
            row = {**e, 'event': name}
            ctx.repo.table('history')[uid()] = row
        for name in ('account.opened','account.closed','money.deposited','money.withdrawn','transfer.completed','fee.charged','operation.reversed'):
            ctx.bus.subscribe(name, record)

    def select(self, key, start='-', end='-', event='-'):
        self.ctx.registry.get(AccountsAPI).get(key, active=False)
        try:
            lower = date.fromisoformat(start) if start != '-' else date.min
            upper = date.fromisoformat(end) if end != '-' else date.max
        except ValueError as exc:
            raise OperationRejected('Дата: YYYY-MM-DD или -') from exc
        if lower > upper:
            raise OperationRejected('Начальная дата позже конечной')
        rows = []
        for row in self.ctx.repo.table('history').values():
            changes = row.get('changes', {})
            if key not in changes and row.get('account_id') != key:
                continue
            if not lower <= date.fromisoformat(row['ts'][:10]) <= upper or (event != '-' and row['event'] != event):
                continue
            rows.append({'operation_id': row.get('operation_id', ''), 'ts': row['ts'], 'event': row['event'], 'delta': display(changes.get(key, 0)), 'currency': row.get('currency', ''), 'fee': display(row.get('fee', 0)) if row.get('account_id') == key else '0.00'})
        return rows

    def statement(self, key, start='-', end='-', event='-'):
        return json.dumps(self.select(key, start, end, event), ensure_ascii=False, indent=2)

    def export(self, key, fmt, filename, start='-', end='-', event='-'):
        if fmt not in ('csv','json'):
            raise OperationRejected('Формат: csv или json')
        rows = self.select(key, start, end, event)
        path = Path(filename)
        try:
            with path.open('x', encoding='utf-8', newline='') as f:
                if fmt == 'json':
                    json.dump(rows, f, ensure_ascii=False, indent=2)
                else:
                    writer = csv.DictWriter(f, fieldnames=['operation_id','ts','event','delta','currency','fee'])
                    writer.writeheader()
                    writer.writerows(rows)
        except FileExistsError as exc:
            raise OperationRejected('Файл уже существует') from exc
        return f'Экспорт: {path} ({len(rows)} строк)'

    def reverse(self, operation_id, reason):
        user = self.ctx.registry.get(AuthAPI).require_admin()
        if not reason.strip():
            raise OperationRejected('Укажите причину отката')
        ctx = self.ctx
        rows = list(ctx.repo.table('history').values())
        if any(r['event'] == 'operation.reversed' and r['operation_id'] == operation_id for r in rows):
            raise OperationRejected('Операция уже отменена')
        row = next((r for r in rows if r.get('operation_id') == operation_id and r['event'] in ('money.deposited','money.withdrawn','transfer.completed')), None)
        if not row or str(row.get('to', '')).startswith('ext:'):
            raise OperationRejected('Операция не найдена или внешний перевод')
        payload = {'operation_id': operation_id, 'reason': reason, 'user_id': user['id'], 'ts': now(), 'currency': row['currency'], 'changes': {k: -v for k,v in row['changes'].items()}}
        with ctx.repo.transaction():
            ctx.bus.publish('operation.reversed', payload)
        return 'Операция отменена'

    def register_commands(self, ctx):
        ctx.cli.register('statement', self.statement, 'statement ACCOUNT [FROM|-] [TO|-] [EVENT|-]')
        ctx.cli.register('export', self.export, 'export ACCOUNT csv|json FILE [FROM|-] [TO|-] [EVENT|-]')
        ctx.cli.register('reverse', self.reverse, 'reverse OPERATION_ID "REASON" (admin)')
