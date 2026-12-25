from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import Task
from app.schemas import TaskCreate, TaskRead, TaskUpdate

MAX_INT = 2**31 - 1  # upper bound of a PostgreSQL INTEGER

router = APIRouter(prefix="/tasks", tags=["tasks"])
SessionDep = Annotated[Session, Depends(get_session)]


def get_task_or_404(task_id: Annotated[int, Path(ge=1, le=MAX_INT)], session: SessionDep) -> Task:
    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
    return task


TaskDep = Annotated[Task, Depends(get_task_or_404)]


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, session: SessionDep) -> Task:
    task = Task(**payload.model_dump())
    session.add(task)
    session.commit()
    return task


@router.get("", response_model=list[TaskRead])
def list_tasks(
    session: SessionDep,
    done: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=MAX_INT)] = 0,
) -> Sequence[Task]:
    query = select(Task).order_by(Task.id).limit(limit).offset(offset)
    if done is not None:
        query = query.where(Task.done == done)
    return session.scalars(query).all()


@router.get("/{task_id}", response_model=TaskRead)
def read_task(task: TaskDep) -> Task:
    return task


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(payload: TaskUpdate, task: TaskDep, session: SessionDep) -> Task:
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(task, field, value)
    session.commit()
    return task


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task: TaskDep, session: SessionDep) -> None:
    session.delete(task)
    session.commit()
