# ДЗ 4. Защита банковского сервера

Доработка учебного сервера из ДЗ-3. Сервер и клиент используют стандартную библиотеку Python 3.12+.

## Запуск (Ubuntu / WSL)

```bash
python3 setup.py
sudo docker pull python:3.12-slim
BASE=$(sudo docker image inspect --format '{{index .RepoDigests 0}}' python:3.12-slim)
sed -i "1cFROM $BASE" Dockerfile
sudo docker compose up --build -d --wait
sudo docker compose ps
sudo docker compose logs --tail 30 bank
```

`setup.py` создаёт случайные пароли в `.env` (не добавлять в Git). Они используются при первом создании базы. Данные хранятся в отдельном Docker volume. Команды `pull`, `inspect` и `sed` фиксируют digest базового образа перед сборкой.

## Клиент

```bash
python3 bank_client.py alice
```

Примеры команд:

```text
BALANCE
TRANSFER 3 10.00 проверка
HISTORY
HISTORY 3
QUIT
```

Клиент сам запрашивает одноразовый токен и создаёт идентификатор перевода. Для `admin` доступны `ADMIN USERS` и `ADMIN STATS`. Произвольный SQL запрещён. Суммы в истории и ADMIN USERS указаны в копейках. Тайм-аут ожидания команды — 30 секунд.

Остановка с сохранением данных: `sudo docker compose down`.

## Проверки

```bash
python3 -m unittest -v test_server 2>&1 | tee test-results.txt
bash scan.sh
```

Для Semgrep используются ранее скачанные правила из `../dz-3/semgrep-rules`. При другом расположении: `RULES_DIR=/путь/semgrep-rules bash scan.sh`. Результаты сохраняются в `semgrep-python.json`, `semgrep-docker.json` и `semgrep-rules.commit`.

Тесты работают на временных базах и локальных портах. Они не изменяют базу контейнера. Вход и переводы в контейнере проверяются отдельно через клиент. Старый протокол переводов из ДЗ-3 изменён: `TRANSFER <to_id> <amount> <request_id> <nonce> [comment]`.

## Ограничения

Сервер учебный и локальный: TLS не реализован, публикация в интернет недопустима. Ограничения уменьшают риск DoS, но не исключают его. Лимиты входов сбрасываются при перезапуске. SQLite и права файлов не защищают от root или владельца Docker. Пароли в окружении контейнера доступны его администратору.
