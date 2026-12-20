# РК-3. BankScope — внешний аудит микросервисов

Аудитор тестирует учебный стенд ДЗ №6 через HTTP API. В проект включена копия нашего исходного стенда (папка `stand/`), чтобы эксперименты не затрагивали ранее созданные задачи.

## Запуск (WSL Ubuntu)

Распаковать архив, перейти в папку `RK_3`. Docker уже установлен для ДЗ №4 и №6.

```bash
cd ~/python-dz3/python-iu8-13M-2026-2027/RK_3
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m coverage run --source=bankscope -m unittest discover -s tests -v
python -m coverage report -m
python -m coverage html
```

Если доступны только обычные процессы Python, а Docker отсутствует:
```bash
python experiments.py --backend local --confirm-disposable-db
```

**Полный эксперимент в Docker** (при необходимости `sudo systemctl start docker`; если пользователь не состоит в группе docker, используется sudo с Python из venv):

```bash
sudo .venv/bin/python experiments.py --backend docker --confirm-disposable-db --output results-docker
```

Скрипт по очереди поднимет исходный стенд и двух мутантов, проверит их по HTTP, остановит Notification на время одного эксперимента, затем вернёт сервис. Для каждого варианта — новые порты, отдельный Compose-проект, временная копия кода и собственные данные. После прогона удаляются только созданные скриптом контейнеры, сети и тома. Существующий ДЗ №6 не изменяется. Во время запуска не прерывать процесс без необходимости.

В Windows можно выполнить локальный вариант из PowerShell:
```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe experiments.py --backend local --confirm-disposable-db
```

## Отдельный аудит уже работающего стенда

В `config.json` заданы URL, пути API, параметры идентичностей (строковое поле actor в нашем ДЗ6), лимит параллелизма, число запусков, время ожидания. По умолчанию три сервиса на 8001–8003. Разрешены только loopback URL.

```bash
# Только чтение, изменяющие проверки SKIP:
python -m bankscope --config config.json --profile full --output results/manual-readonly
# ТОЛЬКО на собственной одноразовой базе:
python -m bankscope --confirm-disposable-db --output results/manual
```

`--profile contract` — быстрая проверка контракта и аутентификации. `--timeout 5 --parallel 5` — переопределение настроек. Возвращаемый код: 0 — нет FAIL/ERROR; 1 — есть FAIL; 2 — есть ERROR. Для остановки сервиса используйте отдельный эксперимент, а не ручной аудит.

## Результаты

- `results/baseline/report.html` и `report.json` — оригинальный стенд.
- `results/mutant_role/`, `results/mutant_final/` — мутанты.
- `results/comparison.json` — новые нарушения и полнота обнаружения.
- `test-results.txt`, `coverage-report.txt` — локальные тесты и покрытие.
- `report.md` — краткий аналитический отчёт.
- `mutants/` — изменения в двух копиях стенда.
- `routes.md` — фактические маршруты, роли и состояния.

Приложенные результаты получены локально с отдельными процессами Uvicorn (Python 3.12.16; FastAPI 0.141.1, Pydantic 2.13.4, httpx 0.28.1). Docker в среде подготовки недоступен, поэтому контейнерный прогон нужно выполнить у себя. Для анализа покрытия использован стандартный модуль trace; если установлен coverage.py, команды выше создадут также HTML-отчёт о покрытии. Результаты Docker могут отличаться по задержкам.

**Важно:** в предоставленном ранее ДЗ6 отсутствует Directory Service и JWT, что отражено в четырёх FAIL; тесты, которым необходимы реальные токены, отмечены SKIP. Проверка actor — это бизнес-правило, а не подтверждённая личность.
