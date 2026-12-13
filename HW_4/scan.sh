#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
RULES=${RULES_DIR:-../dz-3/semgrep-rules}
if [ ! -d "$RULES/python" ] || [ ! -d "$RULES/dockerfile" ]; then
    echo 'Set RULES_DIR to the semgrep-rules repository' >&2
    exit 1
fi
git -C "$RULES" rev-parse HEAD > semgrep-rules.commit
semgrep scan --no-git-ignore --config "$RULES/python" --json --output=semgrep-python.json main.py bank_client.py setup.py
semgrep scan --no-git-ignore --config "$RULES/dockerfile" --json --output=semgrep-docker.json Dockerfile
python3 - <<'PYCODE'
import json
for name in ('semgrep-python.json', 'semgrep-docker.json'):
    with open(name) as f:
        report = json.load(f)
    print(name, 'findings:', len(report['results']), 'errors:', len(report['errors']), 'scanned:', report['paths']['scanned'])
PYCODE
