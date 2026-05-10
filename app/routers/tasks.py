import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import uuid4

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_roles
from app.models.task import Task, TaskStatus
from app.models.transformation import Transformation
from app.models.user import User, UserRole
from app.schemas.task import TaskResponse, TaskStatusUpdate
from app.schemas.transformation import TransformationRequest, TransformationResponse
from app.services.transformations import apply_transformation

router = APIRouter(tags=["Tasks"])


def _ensure_uploads_dir() -> Path:
    upload_dir = Path(settings.uploads_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    return upload_dir


def _save_uploaded_file(upload: UploadFile) -> str:
    if not upload.filename:
        raise HTTPException(status_code=400, detail="Invalid file name")
    if not upload.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are supported")

    uploads_dir = _ensure_uploads_dir()
    filename = f"{uuid4()}_{upload.filename}"
    destination = uploads_dir / filename

    with destination.open("wb") as buffer:
        shutil.copyfileobj(upload.file, buffer)

    return str(destination)


def _assert_task_visibility(task: Task, user: User) -> None:
    is_manager_creator = user.role == UserRole.manager and task.created_by_id == user.id
    is_assigned_dev = user.role == UserRole.developer and task.assigned_to_id == user.id
    if not (is_manager_creator or is_assigned_dev):
        raise HTTPException(status_code=403, detail="You are not allowed to access this task")


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    title: str = Form(..., min_length=1, max_length=200),
    description: Optional[str] = Form(None),
    assigned_to_id: Optional[int] = Form(None),
    due_date: Optional[datetime] = Form(None),
    file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("manager")),
):
    assigned_user: Optional[User] = None
    if assigned_to_id is not None:
        assigned_user = db.query(User).filter(User.id == assigned_to_id).first()
        if not assigned_user:
            raise HTTPException(status_code=404, detail="Assigned developer not found")
        if assigned_user.role != UserRole.developer:
            raise HTTPException(status_code=400, detail="Tasks can only be assigned to developers")

    file_path: Optional[str] = None
    if file:
        file_path = _save_uploaded_file(file)

    task = Task(
        title=title,
        description=description,
        created_by_id=current_user.id,
        assigned_to_id=assigned_user.id if assigned_user else None,
        due_date=due_date,
        file_path=file_path,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.get("/tasks", response_model=list[TaskResponse])
def get_manager_tasks(
    status_filter: Optional[TaskStatus] = Query(None, alias="status"),
    assigned_to_id: Optional[int] = Query(None),
    due_before: Optional[datetime] = Query(None),
    due_after: Optional[datetime] = Query(None),
    sort_by: str = Query("created_at", pattern="^(created_at|due_date|status)$"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("manager")),
):
    query = (
        db.query(Task)
        .options(joinedload(Task.transformations))
        .filter(Task.created_by_id == current_user.id)
    )

    if status_filter:
        query = query.filter(Task.status == status_filter)
    if assigned_to_id:
        query = query.filter(Task.assigned_to_id == assigned_to_id)
    if due_before:
        query = query.filter(Task.due_date <= due_before)
    if due_after:
        query = query.filter(Task.due_date >= due_after)

    sort_column = getattr(Task, sort_by)
    query = query.order_by(sort_column.asc() if sort_order == "asc" else sort_column.desc())
    return query.all()


@router.get("/my-tasks", response_model=list[TaskResponse])
def get_developer_tasks(
    status_filter: Optional[TaskStatus] = Query(None, alias="status"),
    due_before: Optional[datetime] = Query(None),
    due_after: Optional[datetime] = Query(None),
    sort_by: str = Query("created_at", pattern="^(created_at|due_date|status)$"),
    sort_order: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("developer")),
):
    query = (
        db.query(Task)
        .options(joinedload(Task.transformations))
        .filter(Task.assigned_to_id == current_user.id)
    )

    if status_filter:
        query = query.filter(Task.status == status_filter)
    if due_before:
        query = query.filter(Task.due_date <= due_before)
    if due_after:
        query = query.filter(Task.due_date >= due_after)

    sort_column = getattr(Task, sort_by)
    query = query.order_by(sort_column.asc() if sort_order == "asc" else sort_column.desc())
    return query.all()


@router.patch("/my-tasks/{task_id}/status", response_model=TaskResponse)
def update_my_task_status(
    task_id: int,
    payload: TaskStatusUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("developer")),
):
    task = db.query(Task).filter(Task.id == task_id, Task.assigned_to_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    task.status = payload.status
    db.commit()
    db.refresh(task)
    return task


@router.post("/my-tasks/{task_id}/transform", response_model=TransformationResponse)
def transform_my_task_file(
    task_id: int,
    payload: TransformationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("developer")),
):
    task = db.query(Task).filter(Task.id == task_id, Task.assigned_to_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not task.file_path:
        raise HTTPException(status_code=400, detail="Task has no attached CSV file")
    if not os.path.exists(task.file_path):
        raise HTTPException(status_code=404, detail="Task file not found on server")

    try:
        dataframe = pd.read_csv(task.file_path)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Unable to read CSV file: {exc}") from exc

    transformed_df, metrics = apply_transformation(dataframe, payload.level)

    transformed_dir = _ensure_uploads_dir() / "transformed"
    transformed_dir.mkdir(parents=True, exist_ok=True)
    output_filename = f"task_{task.id}_{payload.level.value}_{uuid4()}.csv"
    output_path = transformed_dir / output_filename
    transformed_df.to_csv(output_path, index=False)

    run = Transformation(
        task_id=task.id,
        transformed_by_id=current_user.id,
        level=payload.level,
        output_file_path=str(output_path),
        metrics=metrics,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


@router.get("/tasks/{task_id}/download")
def download_task_file(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    _assert_task_visibility(task, current_user)

    if not task.file_path:
        raise HTTPException(status_code=404, detail="No file attached to this task")
    if not os.path.exists(task.file_path):
        raise HTTPException(status_code=404, detail="File not found on server")

    filename = Path(task.file_path).name
    return FileResponse(task.file_path, media_type="text/csv", filename=filename)
