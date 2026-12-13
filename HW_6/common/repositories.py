import json
import os
import threading
from pathlib import Path


class JsonRepository:
    """One instance per file, one worker per service."""

    def __init__(self, path: str):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self._write([])

    def _read(self):
        with self.path.open(encoding='utf-8') as file:
            return json.load(file)

    def _write(self, items):
        temp = self.path.with_suffix(self.path.suffix + '.tmp')
        with temp.open('w', encoding='utf-8') as file:
            json.dump(items, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, self.path)

    def get_all(self):
        with self.lock:
            return self._read()

    def get_by_id(self, item_id):
        return next((row for row in self.get_all() if row['id'] == item_id), None)

    def add(self, item):
        with self.lock:
            rows = self._read()
            existing = next((row for row in rows if row['id'] == item['id']), None)
            if existing is not None:
                return existing
            rows.append(item)
            self._write(rows)
            return item

    def update(self, item_id, transform):
        # Read, validate and write under a single lock.
        with self.lock:
            rows = self._read()
            for index, row in enumerate(rows):
                if row['id'] == item_id:
                    before = row
                    after = transform(row.copy())
                    rows[index] = after
                    self._write(rows)
                    return before, after
        return None
