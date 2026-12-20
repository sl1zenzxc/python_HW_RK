import json
import logging
import os
from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5
import httpx
from common.schemas import Event, new_id, now

logger = logging.getLogger('tasks')
FINAL = {'done', 'rejected'}
TRANSITIONS = {'new': {'in_progress'}, 'in_progress': {'on_review', 'rejected'},
               'on_review': {'done', 'rejected'}, 'done': set(), 'rejected': set()}


class DomainError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message
        super().__init__(message)


class TaskService:
    def __init__(self, repository):
        self.repo = repository
        self.urls = [os.environ['NOTIFICATION_URL'], os.environ['AUDIT_URL']]
        self.timeout = float(os.environ['EVENT_TIMEOUT_SECONDS'])
        self.managers = json.loads(os.environ['DEPARTMENT_MANAGERS_JSON'])
        self.window = timedelta(hours=float(os.environ['DEADLINE_WINDOW_HOURS']))

    def emit(self, action, actor, old, new, event_id=None):
        event = Event(event_id=event_id or new_id(), task_id=new['id'], action=action,
                      actor=actor, old_value=old, new_value=new, timestamp=now())
        success = True
        for url in self.urls:
            try:
                response = httpx.post(f'{url}/events', json=event.model_dump(mode='json'), timeout=self.timeout)
                response.raise_for_status()
            except httpx.HTTPError as error:
                logger.warning('Event %s not delivered to %s: %s', action, url, error)
                success = False
        return success

    def create(self, data):
        stamp = now()
        task = self.repo.add(dict(data.model_dump(mode='json'), id=new_id(), status='new',
                                  created_at=stamp, updated_at=stamp, comments=[]))
        self.emit('task_created', data.author, None, task)
        return task

    def get(self, task_id):
        task = self.repo.get_by_id(task_id)
        if task is None:
            raise DomainError(404, 'Задача не найдена')
        return task

    def list(self, department=None, status=None, priority=None, assignee=None):
        return [task for task in self.repo.get_all()
                if (department is None or department in (task['from_department'], task['to_department']))
                and (status is None or task['status'] == status)
                and (priority is None or task['priority'] == priority)
                and (assignee is None or task['assignee'] == assignee)]

    def change(self, task_id, action, actor, transform):
        def apply(task):
            updated = transform(task)
            updated['updated_at'] = now()
            return updated
        result = self.repo.update(task_id, apply)
        if result is None:
            raise DomainError(404, 'Задача не найдена')
        before, after = result
        self.emit(action, actor, before, after)
        return after

    @staticmethod
    def active(task):
        if task['status'] in FINAL:
            raise DomainError(409, 'Задача уже завершена или отклонена')

    def edit(self, task_id, data):
        fields = data.model_dump(mode='json', exclude_unset=True, exclude={'actor'})
        if not fields:
            raise DomainError(422, 'Нет полей для изменения')
        def transform(task):
            self.active(task)
            return dict(task, **fields)
        return self.change(task_id, 'task_updated', data.actor, transform)

    def status(self, task_id, data):
        def transform(task):
            if data.status not in TRANSITIONS[task['status']]:
                raise DomainError(409, 'Недопустимый переход статуса')
            if data.status == 'done' and data.actor not in (task['author'], self.managers.get(task['from_department'])):
                raise DomainError(403, 'Закрыть задачу может автор или менеджер отдела-инициатора')
            if data.status == 'rejected' and not data.comment:
                raise DomainError(422, 'Для отклонения необходим комментарий')
            comments = task['comments'] + ([self.comment_record(data.actor, data.comment)] if data.comment else [])
            return dict(task, status=data.status, comments=comments)
        return self.change(task_id, 'status_changed', data.actor, transform)

    def transfer(self, task_id, data):
        def transform(task):
            self.active(task)
            if task['to_department'] == data.to_department:
                raise DomainError(409, 'Выберите другой отдел')
            return dict(task, to_department=data.to_department, assignee=None, status='new')
        return self.change(task_id, 'task_transferred', data.actor, transform)

    @staticmethod
    def comment_record(actor, text):
        return {'id': new_id(), 'author': actor, 'text': text, 'created_at': now()}

    def comment(self, task_id, data):
        comment = self.comment_record(data.actor, data.text)
        self.change(task_id, 'comment_added', data.actor,
                    lambda task: dict(task, comments=task['comments'] + [comment]))
        return comment

    def deadlines(self):
        current = datetime.now(timezone.utc)
        for task in self.repo.get_all():
            if not task['deadline'] or task['status'] in FINAL:
                continue
            due = datetime.fromisoformat(task['deadline'])
            if current < due <= current + self.window:
                # Same task/deadline yields same event; receivers ignore duplicates.
                event_id = uuid5(NAMESPACE_URL, f"deadline:{task['id']}:{due.isoformat()}").hex
                self.emit('deadline_near', 'system', None, task, event_id)
