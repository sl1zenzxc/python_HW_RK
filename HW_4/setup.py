"""Generate local demo credentials without overwriting existing ones."""
import os
import secrets
from pathlib import Path

path = Path(__file__).with_name('.env')
try:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
except FileExistsError:
    print('.env already exists; unchanged')
else:
    with os.fdopen(fd, 'w') as f:
        for user in ('ADMIN', 'ALICE', 'BOB'):
            f.write(f'BANK_{user}_PASSWORD={secrets.token_hex(24)}\n')
    print('Created .env; keep it private')
