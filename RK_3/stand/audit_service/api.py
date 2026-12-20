import os
from fastapi import FastAPI
from audit_service.schemas import Event
from audit_service.repositories import AuditRepository
from audit_service.services import AuditService

app = FastAPI(title='Audit Service — журнал изменений')
service = AuditService(AuditRepository(os.environ['AUDIT_DATA_PATH']))


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.post('/events', status_code=201)
def receive(event: Event):
    return service.receive(event)


@app.get('/audit')
def audit(task_id: str | None = None, actor: str | None = None):
    return service.list(task_id, actor)
