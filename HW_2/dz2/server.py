import json
import logging
from http.server import BaseHTTPRequestHandler, HTTPServer
from pydantic import BaseModel, Field, ValidationError

HOST = "127.0.0.1"
PORT = 8000


class UserStats(BaseModel):
    name: str
    game: str
    level: int = Field(ge=0)
    score: int = Field(ge=0)
    playtime_hours: int = Field(ge=0)


class ScoreUpdate(BaseModel):
    score: int = Field(strict=True, ge=0)


USERS_DATA = {
    "user1": UserStats(name="Алексей", game="Dota 2", level=42, score=15320, playtime_hours=210),
    "user2": UserStats(name="Мария", game="Valorant", level=30, score=9870, playtime_hours=95),
    "user3": UserStats(name="Игорь", game="CS2", level=55, score=21000, playtime_hours=340),
}

logging.basicConfig(filename="server.log", filemode="w", encoding="utf-8",
                    level=logging.INFO, format="%(asctime)s %(message)s")


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(3)

    def log_message(self, format, *args):
        logging.info(format, *args)

    def reply(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        logging.info("%s %s -> %s %s", self.command, self.path, code, body.decode("utf-8"))
        try:
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except OSError:
            logging.warning("Клиент отключился до получения ответа")

    def process(self):
        parts = self.path.split("?", 1)[0].strip("/").split("/")
        list_route = parts == ["users"]
        user_route = len(parts) == 2 and parts[0] == "users"
        score_route = len(parts) == 3 and parts[0] == "users" and parts[2] == "score"

        if not (list_route or user_route or score_route):
            self.reply(404, {"error": "Маршрут не найден"})
            return
        allowed = "POST" if score_route else "GET"
        if self.command != allowed:
            self.reply(405, {"error": "Метод не поддерживается"})
            return

        try:
            if list_route:
                self.reply(200, {key: user.model_dump() for key, user in USERS_DATA.items()})
                return
            user = USERS_DATA.get(parts[1])
            if user is None:
                self.reply(404, {"error": "Пользователь не найден"})
                return
            if user_route:
                self.reply(200, user.model_dump())
                return

            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                raise ValueError("Тело запроса пустое")
            if length > 10000:
                raise ValueError("Тело запроса слишком большое")
            body = self.rfile.read(length)
            if len(body) != length:
                raise ValueError("Тело запроса получено не полностью")
            update = ScoreUpdate.model_validate_json(body)
            user.score += update.score
            self.reply(200, user.model_dump())
        except ValidationError as error:
            kind = error.errors()[0]["type"]
            message = "Невалидный JSON" if kind == "json_invalid" else "Нужно поле score: целое число не меньше нуля"
            self.reply(400, {"error": message})
        except (ValueError, TimeoutError, ConnectionError) as error:
            self.reply(400, {"error": str(error)})
        except Exception:
            logging.exception("Ошибка обработки запроса")
            self.reply(500, {"error": "Внутренняя ошибка сервера"})

    do_GET = process
    do_POST = process
    do_DELETE = process
    do_PUT = process
    do_PATCH = process
    do_HEAD = process
    do_OPTIONS = process


if __name__ == "__main__":
    server = HTTPServer((HOST, PORT), Handler)
    print(f"Сервер: http://{HOST}:{PORT}. Остановка: Ctrl+C", flush=True)
    logging.info("Сервер запущен")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        logging.info("Сервер остановлен")
