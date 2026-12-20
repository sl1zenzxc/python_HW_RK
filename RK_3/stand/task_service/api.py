import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from task_service.repositories import TaskRepository
from task_service.schemas import TaskCreate, TaskUpdate, StatusUpdate, Transfer, CommentCreate, Status, Priority
from task_service.services import TaskService, DomainError

logging.basicConfig(level=logging.INFO)
service = TaskService(TaskRepository(os.environ['TASK_DATA_PATH']))


async def deadline_loop():
    while True:
        try:
            await asyncio.to_thread(service.deadlines)
        except Exception:
            logging.exception('Deadline check failed')
        await asyncio.sleep(float(os.environ['DEADLINE_SCAN_SECONDS']))


@asynccontextmanager
async def lifespan(app):
    job = asyncio.create_task(deadline_loop())
    yield
    job.cancel()
    with suppress(asyncio.CancelledError):
        await job


app = FastAPI(title='Task Service — задачи банка', lifespan=lifespan)


@app.exception_handler(DomainError)
async def domain_error(request: Request, error: DomainError):
    return JSONResponse(status_code=error.code, content={'detail': error.message})


@app.get('/health')
def health():
    return {'status': 'ok'}


@app.post('/tasks', status_code=201)
def create(data: TaskCreate):
    return service.create(data)


@app.get('/tasks')
def list_tasks(department: str | None = None, status: Status | None = None,
               priority: Priority | None = None, assignee: str | None = None):
    return service.list(department, status, priority, assignee)


@app.get('/tasks/{task_id}')
def get(task_id: str):
    return service.get(task_id)


@app.patch('/tasks/{task_id}')
def edit(task_id: str, data: TaskUpdate):
    return service.edit(task_id, data)


@app.patch('/tasks/{task_id}/status')
def status(task_id: str, data: StatusUpdate):
    return service.status(task_id, data)


@app.post('/tasks/{task_id}/transfer')
def transfer(task_id: str, data: Transfer):
    return service.transfer(task_id, data)


@app.get('/tasks/{task_id}/comments')
def comments(task_id: str):
    return service.get(task_id)['comments']


@app.post('/tasks/{task_id}/comments', status_code=201)
def comment(task_id: str, data: CommentCreate):
    return service.comment(task_id, data)
