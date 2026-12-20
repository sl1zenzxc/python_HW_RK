import logging
import os
from fastapi import FastAPI, HTTPException
from notification_service.schemas import Event
from notification_service.repositories import NotificationRepository
from notification_service.services import NotificationService

logging.basicConfig(level=logging.INFO)
app = FastAPI(title='Notification Service — уведомления')
service = NotificationService(NotificationRepository(os.environ['NOTIFICATION_DATA_PATH']))


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.post('/events', status_code=201)
def receive(event: Event):
    return service.receive(event)


@app.get('/notifications')
def notifications(department: str | None = None, recipient: str | None = None):
    return service.list(department, recipient)


@app.post('/notifications/{notification_id}/read')
def read(notification_id: str):
    item = service.read(notification_id)
    if item is None:
        raise HTTPException(404, 'Уведомление не найдено')
    return item
