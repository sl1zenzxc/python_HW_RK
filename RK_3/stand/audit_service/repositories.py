import json
import os
import threading
from pathlib import Path


class AuditRepository:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)
        self.lock = threading.Lock()

    def _read(self):
        with self.path.open(encoding='utf-8') as file:
            return [json.loads(line) for line in file if line.strip()]

    def get_all(self):
        with self.lock:
            return self._read()

    def add(self, item):
        with self.lock:
            for row in self._read():
                if row['event_id'] == item['event_id']:
                    return row
            with self.path.open('a', encoding='utf-8') as file:
                file.write(json.dumps(item, ensure_ascii=False) + '\n')
                file.flush()
                os.fsync(file.fileno())
            return item
