import http.client
import json
import logging
import socket
import sys

HOST = "127.0.0.1"
PORT = 8000

logging.basicConfig(filename="client.log", filemode="w", encoding="utf-8",
                    level=logging.INFO, format="%(asctime)s %(message)s")


def request(method, path, body=None):
    connection = http.client.HTTPConnection(HOST, PORT, timeout=5)
    try:
        connection.request(method, path, body=body,
                           headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        text = response.read().decode("utf-8")
        logging.info("%s %s -> %s %s", method, path, response.status, text)
        print(f"{method} {path}: {response.status}\n{text}")
        return response.status, json.loads(text)
    finally:
        connection.close()


def tests():
    cases = [
        ("Все пользователи", "GET", "/users", None, 200),
        ("Один пользователь", "GET", "/users/user2", None, 200),
        ("Добавление очков", "POST", "/users/user1/score", '{"score":100}', 200),
        ("Несуществующий пользователь", "GET", "/users/user99", None, 404),
        ("Несуществующий маршрут", "GET", "/missing", None, 404),
        ("Пустое тело", "POST", "/users/user1/score", None, 400),
        ("Невалидный JSON", "POST", "/users/user1/score", '{"score":', 400),
        ("Строка вместо числа", "POST", "/users/user1/score", '{"score":"abc"}', 400),
        ("Нет поля score", "POST", "/users/user1/score", '{}', 400),
        ("Отрицательные очки", "POST", "/users/user1/score", '{"score":-1}', 400),
        ("Логическое значение", "POST", "/users/user1/score", '{"score":true}', 400),
        ("Неподходящий метод", "DELETE", "/users", None, 405),
        ("GET вместо POST", "GET", "/users/user1/score", None, 405),
    ]
    results = []
    report = []
    _, initial = request("GET", "/users/user1")
    for name, method, path, body, expected in cases:
        status, data = request(method, path, body)
        passed = status == expected
        if name == "Добавление очков":
            passed = passed and data["score"] == initial["score"] + 100
        results.append(passed)
        results_text = f"{name}: ожидался {expected}, получен {status}. {'OK' if passed else 'ОШИБКА'}"
        results_text += "\n" + json.dumps(data, ensure_ascii=False)
        report.append(results_text)

    with socket.create_connection((HOST, PORT), timeout=5) as sock:
        sock.sendall(b"POST /users/user1/score HTTP/1.1\r\nHost: localhost\r\nContent-Length: 100\r\n\r\n" + b'{"score":')
        sock.shutdown(socket.SHUT_WR)
        response = b""
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            response += chunk
    passed = response.startswith(b"HTTP/1.0 400")
    results.append(passed)
    report.append("Прервана отправка тела: " + response.decode("utf-8"))
    logging.info("Прервана отправка тела: %s", response.decode("utf-8"))

    status, final = request("GET", "/users/user1")
    passed = status == 200 and final["score"] == initial["score"] + 100
    results.append(passed)
    report.append(f"После ошибок: GET /users/user1 -> {status}; счет {final.get('score')}. "
                  + ("Сервер работает, ошибочные запросы счет не изменили." if passed else "ОШИБКА"))
    with open("test_results.txt", "w", encoding="utf-8") as file:
        file.write("\n\n".join(report))
        file.write(f"\n\nПроверок пройдено: {sum(results)} из {len(results)}\n")
    print(f"Проверок пройдено: {sum(results)} из {len(results)}")
    return all(results)


def menu():
    print("1 — все пользователи; 2 — один пользователь; 3 — добавить очки")
    print("test — тестирование; exit — выход")
    while True:
        choice = input("> ").strip()
        if choice == "exit":
            return
        if choice == "test":
            tests()
        elif choice == "1":
            request("GET", "/users")
        elif choice == "2":
            request("GET", "/users/" + input("ID (например user1): ").strip())
        elif choice == "3":
            user_id = input("ID: ").strip()
            try:
                score = int(input("Сколько очков добавить: "))
            except ValueError:
                print("Введите целое число")
                continue
            request("POST", f"/users/{user_id}/score", json.dumps({"score": score}))
        else:
            print("Введите 1, 2, 3, test или exit")


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "test":
            sys.exit(0 if tests() else 1)
        menu()
    except (OSError, http.client.HTTPException) as error:
        print(f"Ошибка соединения: {error}. Проверьте, запущен ли server.py.")
        sys.exit(1)
