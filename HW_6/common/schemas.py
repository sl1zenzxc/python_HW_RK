from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, StringConstraints, AwareDatetime

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


def now():
    return datetime.now(timezone.utc).isoformat()


def new_id():
    return uuid4().hex


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Event(StrictModel):
    event_id: Text
    task_id: Text
    action: Literal['task_created', 'task_updated', 'status_changed', 'task_transferred', 'comment_added', 'deadline_near']
    actor: Text
    old_value: dict | None = None
    new_value: dict
    timestamp: AwareDatetime
