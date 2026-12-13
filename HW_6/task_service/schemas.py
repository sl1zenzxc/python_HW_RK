from typing import Annotated, Literal
from pydantic import AwareDatetime, StringConstraints, field_validator
from common.schemas import StrictModel, Text

Priority = Literal['low', 'medium', 'high', 'critical']
Status = Literal['new', 'in_progress', 'on_review', 'done', 'rejected']
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=5000)]
Comment = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class TaskCreate(StrictModel):
    title: Title
    description: Description = ''
    from_department: Text
    to_department: Text
    author: Text
    assignee: Text | None = None
    priority: Priority = 'medium'
    deadline: AwareDatetime | None = None


class TaskUpdate(StrictModel):
    actor: Text
    title: Title | None = None
    description: Description | None = None
    assignee: Text | None = None
    priority: Priority | None = None
    deadline: AwareDatetime | None = None

    @field_validator('title', 'description', 'priority')
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError('Поле не может быть null')
        return value


class StatusUpdate(StrictModel):
    actor: Text
    status: Status
    comment: Comment | None = None


class Transfer(StrictModel):
    actor: Text
    to_department: Text


class CommentCreate(StrictModel):
    actor: Text
    text: Comment
