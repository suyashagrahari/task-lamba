from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models.task import TaskStatus
from app.schemas.transformation import TransformationResponse


class TaskStatusUpdate(BaseModel):
    status: TaskStatus


class TaskResponse(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    created_by_id: int
    assigned_to_id: Optional[int] = None
    status: TaskStatus
    due_date: Optional[datetime] = None
    file_path: Optional[str] = None
    created_at: datetime
    transformations: list[TransformationResponse] = []

    model_config = ConfigDict(from_attributes=True)
