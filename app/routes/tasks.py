"""
Rutas para gestión de tareas
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime, timedelta
from app.database import get_db
from app.models.task import Task, PriorityEnum
from app.schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskStats

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("/", response_model=List[TaskResponse])
async def get_tasks(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=500),
    is_completed: Optional[bool] = None,
    priority: Optional[PriorityEnum] = None,
    db: Session = Depends(get_db)
):
    """
    Obtener lista de tareas con filtros opcionales
    """
    query = db.query(Task)
    
    if is_completed is not None:
        query = query.filter(Task.is_completed == is_completed)
    
    if priority:
        query = query.filter(Task.priority == priority)
    
    tasks = query.order_by(Task.created_at.desc()).offset(skip).limit(limit).all()
    return tasks


@router.get("/stats", response_model=TaskStats)
async def get_stats(db: Session = Depends(get_db)):
    """
    Obtener estadísticas de tareas
    """
    total = db.query(Task).count()
    completed = db.query(Task).filter(Task.is_completed == True).count()
    pending = total - completed
    
    # Tareas por prioridad
    by_priority = {
        "low": db.query(Task).filter(Task.priority == PriorityEnum.low).count(),
        "medium": db.query(Task).filter(Task.priority == PriorityEnum.medium).count(),
        "high": db.query(Task).filter(Task.priority == PriorityEnum.high).count()
    }
    
    # Tareas que vencen en los próximos 3 días
    three_days_later = datetime.now() + timedelta(days=3)
    due_soon = db.query(Task).filter(
        Task.is_completed == False,
        Task.due_date != None,
        Task.due_date <= three_days_later,
        Task.due_date >= datetime.now()
    ).count()
    
    return TaskStats(
        total=total,
        completed=completed,
        pending=pending,
        by_priority=by_priority,
        due_soon=due_soon
    )


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(task_id: int, db: Session = Depends(get_db)):
    """
    Obtener una tarea por ID
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")
    return task


@router.post("/", response_model=TaskResponse, status_code=201)
async def create_task(task: TaskCreate, db: Session = Depends(get_db)):
    """
    Crear una nueva tarea
    """
    db_task = Task(
        title=task.title,
        description=task.description,
        priority=task.priority,
        due_date=task.due_date
    )
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return db_task


@router.put("/{task_id}", response_model=TaskResponse)
async def update_task(task_id: int, task: TaskUpdate, db: Session = Depends(get_db)):
    """
    Actualizar una tarea existente
    """
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")
    
    update_data = task.dict(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_task, field, value)
    
    db.commit()
    db.refresh(db_task)
    return db_task


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: int, db: Session = Depends(get_db)):
    """
    Eliminar una tarea
    """
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")
    
    db.delete(db_task)
    db.commit()
    return None


@router.patch("/{task_id}/complete", response_model=TaskResponse)
async def complete_task(task_id: int, db: Session = Depends(get_db)):
    """
    Marcar tarea como completada
    """
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")
    
    db_task.is_completed = True
    db.commit()
    db.refresh(db_task)
    return db_task


@router.patch("/{task_id}/incomplete", response_model=TaskResponse)
async def incomplete_task(task_id: int, db: Session = Depends(get_db)):
    """
    Marcar tarea como incompleta
    """
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Tarea no encontrada")
    
    db_task.is_completed = False
    db.commit()
    db.refresh(db_task)
    return db_task