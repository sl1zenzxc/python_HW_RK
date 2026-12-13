"""Interactive client for the local server."""
import socket
import sys
import uuid
from pathlib import Path


def main():
    login = sys.argv[1] if len(sys.argv) > 1 else 'alice'
    values = dict(line.split('=', 1) for line in Path(__file__).with_name('.env').read_text().splitlines())
    password = values['BANK_' + login.upper() + '_PASSWORD']
    with socket.create_connection(('127.0.0.1', 9999), timeout=5) as conn, conn.makefile('rb') as reader:
        def request(line):
            conn.sendall((line + '\n').encode())
            return reader.readline().decode().rstrip()
        print(reader.readline().decode().rstrip())
        reply = request(f'LOGIN {login} {password}')
        print(reply)
        if not reply.startswith('OK|'):
            return
        while True:
            try:
                line = input('> ').strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not line:
                continue
            parts = line.split(maxsplit=3)
            if parts[0].upper() == 'TRANSFER' and len(parts) >= 3:
                nonce = request('NONCE')
                if not nonce.startswith('OK|'):
                    print(nonce)
                    continue
                comment = parts[3] if len(parts) == 4 else ''
                line = f'TRANSFER {parts[1]} {parts[2]} {uuid.uuid4().hex} {nonce[3:]} {comment}'
            reply = request(line)
            print(reply)
            if reply == 'BYE' or not reply:
                break


if __name__ == '__main__':
    main()
