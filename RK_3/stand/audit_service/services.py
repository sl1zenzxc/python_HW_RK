class AuditService:
    def __init__(self, repository):
        self.repo = repository

    def receive(self, event):
        return self.repo.add(event.model_dump(mode='json'))

    def list(self, task_id=None, actor=None):
        return [record for record in self.repo.get_all()
                if (task_id is None or record['task_id'] == task_id)
                and (actor is None or record['actor'] == actor)]
