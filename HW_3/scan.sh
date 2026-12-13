#!/bin/bash
set -e
cd -- "$(dirname -- "$0")"

# Скачиваем правила при первом запуске.
if [ ! -d semgrep-rules/python ]; then
    git clone --depth 1 https://github.com/semgrep/semgrep-rules.git semgrep-rules
fi

# При наличии зафиксированной версии используем именно её.
if [ -s semgrep-rules.commit ]; then
    revision=$(cat semgrep-rules.commit)
    if [ "$(git -C semgrep-rules rev-parse HEAD)" != "$revision" ]; then
        git -C semgrep-rules fetch --depth 1 origin "$revision"
        git -C semgrep-rules checkout --detach "$revision"
    fi
fi

# Копируем только правила Python, исключая служебные YAML репозитория.
rm -rf -- semgrep-rules-yaml
mkdir -p semgrep-rules-yaml
find semgrep-rules/python -type f \( -name '*.yaml' -o -name '*.yml' \) \
    -exec cp --parents {} semgrep-rules-yaml/ \;

semgrep --config semgrep-rules-yaml/ \
        --json \
        --output=semgrep-report.json \
        main.py
