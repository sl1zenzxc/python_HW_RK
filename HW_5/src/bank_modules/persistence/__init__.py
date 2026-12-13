from contextlib import contextmanager
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import os
import tempfile
from core.module import BankModule
from core.protocols import Repository

class Store:
    """Единый интерфейс хранения. Один процесс, транзакции с откатом состояния."""
    def __init__(self, backend, path):
        self.backend = backend
        self.path = Path(path)
        self.conn = None
        self.state = {}
        self.depth = 0
        if backend == 'json' and self.path.exists():
            self.state = json.loads(self.path.read_text(encoding='utf-8'))
        elif backend == 'sqlite':
            self.conn = sqlite3.connect(self.path)
            self.conn.execute('CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')
            row = self.conn.execute('SELECT payload FROM state WHERE id=1').fetchone()
            self.state = json.loads(row[0]) if row else {}
        elif backend not in ('json', 'memory'):
            raise ValueError('Неизвестный тип хранилища')

    def table(self, name):
        return self.state.setdefault(name, {})

    def _save(self):
        if self.backend == 'memory':
            return
        payload = json.dumps(self.state, ensure_ascii=False)
        if self.backend == 'sqlite':
            with self.conn:
                self.conn.execute('INSERT OR REPLACE INTO state(id,payload) VALUES(1,?)', (payload,))
        else:
            fd, temp = tempfile.mkstemp(dir=self.path.parent)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    f.write(payload)
                os.replace(temp, self.path)
            finally:
                if os.path.exists(temp):
                    os.unlink(temp)

    @contextmanager
    def transaction(self):
        before = deepcopy(self.state)
        self.depth += 1
        try:
            yield
            if self.depth == 1:
                self._save()
        except BaseException:
            self.state = before
            raise
        finally:
            self.depth -= 1

    def close(self):
        if self.conn is not None:
            self.conn.close()

class Module(BankModule):
    def initialize(self, ctx):
        config = ctx.config.get('storage', {})
        ctx.registry.register(Repository, Store(config.get('backend', 'memory'), config.get('path', 'bank.sqlite3')))
