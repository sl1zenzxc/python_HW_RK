import logging
from common.schemas import now

logger = logging.getLogger('notifications')
MESSAGES = {'task_created': 'Новая задача', 'status_changed': 'Изменён статус',
            'task_transferred': 'Задача передана', 'deadline_near': 'Приближается срок'}


class NotificationService:
    def __init__(self, repository):
        self.repo = repository

    def receive(self, event):
        if event.action not in MESSAGES:
            return {'accepted': True, 'notification': None}
        task = event.new_value
        department = task.get('from_department') if task.get('status') in ('on_review', 'done', 'rejected') else task.get('to_department')
        recipient = task.get('author') if department == task.get('from_department') else task.get('assignee')
        item = {'id': event.event_id, 'task_id': event.task_id, 'department': department,
                'recipient': recipient, 'text': f"{MESSAGES[event.action]}: {task.get('title', '')} ({task.get('status', '')})",
                'is_read': False, 'created_at': now()}
        saved = self.repo.add(item)
        logger.info('Notification %s: %s', saved['id'], saved['text'])
        return {'accepted': True, 'notification': saved}

    def list(self, department=None, recipient=None):
        return [item for item in self.repo.get_all() if (department is None or item['department'] == department)
                and (recipient is None or item['recipient'] == recipient)]

    def read(self, item_id):
        result = self.repo.update(item_id, lambda item: dict(item, is_read=True))
        return result[1] if result else None
