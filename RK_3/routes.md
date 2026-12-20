# Фактический контракт ДЗ №6

| Сервис | Метод | Маршрут | Назначение |
|---|---|---|---|
| Все три | GET | /health | Доступность |
| Все три | GET | /openapi.json, /docs | Контракт и Swagger |
| Task :8001 | POST | /tasks | Создание |
| Task | GET | /tasks | Список, department/status/priority/assignee |
| Task | GET, PATCH | /tasks/{task_id} | Чтение, изменение |
| Task | PATCH | /tasks/{task_id}/status | Статус (actor, status, comment) |
| Task | POST | /tasks/{task_id}/transfer | Передача (actor, to_department) |
| Task | GET, POST | /tasks/{task_id}/comments | Комментарии |
| Notification :8002 | POST | /events | Приём события |
| Notification | GET | /notifications | Фильтры department, recipient |
| Notification | POST | /notifications/{notification_id}/read | Прочитано |
| Audit :8003 | POST | /events | Добавление записи |
| Audit | GET | /audit | Фильтры task_id, actor |
| Directory | — | /auth/login | Не реализован |

URL могут переопределяться конфигурацией. Отдельных маршрутов PUT/PATCH/DELETE у Audit нет.

## Матрица прав (по заданию)

| Операция | Админ | Автор | Исполнитель | Чужой отдел |
|---|---|---|---|---|
| Создать | ? | + | ? | ? |
| Прочитать | ? | + | + | − |
| Взять в работу | ? | ? | + | − |
| Закрыть | ? | + | − | − |
| Передать | ? | ? | ? | − |

«?» — роль не определена исходным требованием. Матрица преобразуется в SKIP, так как в стенде нет проверяемой идентичности. Отдельно проверяется чтение без токена и бизнес-ограничение на закрытие по полю actor: автор и менеджер отдела-инициатора могут завершить задачу, остальные — нет.

## Граф состояний

- new → in_progress;
- in_progress → on_review или rejected;
- on_review → done или rejected;
- done, rejected — финальные состояния.
- Передача в другой отдел из нефинального состояния переводит задачу в new, assignee = null.
- Для rejected обязателен комментарий.
