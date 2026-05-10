from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.transformation import TransformationLevel


class TransformationRequest(BaseModel):
    level: TransformationLevel


class TransformationResponse(BaseModel):
    id: int
    task_id: int
    transformed_by_id: int
    level: TransformationLevel
    output_file_path: str
    metrics: dict
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
