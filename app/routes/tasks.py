"""
Rutas y endpoints para gestión de tareas
"""
import logging
from typing import List, Optional
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel, Field
from datetime import datetime

from app.database import get_db
from app.models.task import Task

logger = logging.getLogger(__name__)

router = APIRouter()


class TaskCreate(BaseModel):
    """Schema para crear una nueva tarea"""
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    status: str = Field(default="pending", pattern="^(pending|in_progress|completed)$")
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    due_date: Optional[datetime] = None


class TaskUpdate(BaseModel):
    """Schema para actualizar una tarea existente"""
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(pending|in_progress|completed)$")
    priority: Optional[str] = Field(None, pattern="^(low|medium|high)$")
    due_date: Optional[datetime] = None


class TaskResponse(BaseModel):
    """Schema de respuesta para tareas"""
    id: int
    title: str
    description: Optional[str]
    status: str
    priority: str
    created_at: datetime
    updated_at: datetime
    due_date: Optional[datetime]

    class Config:
        from_attributes = True


@router.get("/tasks", response_model=List[TaskResponse])
async def get_tasks(
    status: Optional[str] = Query(None, regex="^(pending|in_progress|completed)$"),
    priority: Optional[str] = Query(None, regex="^(low|medium|high)$"),
    search: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: Session = Depends(get_db)
):
    """
    Obtiene lista de tareas con filtros opcionales
    
    Args:
        status: Filtrar por estado
        priority: Filtrar por prioridad
        search: Buscar en título y descripción
        skip: Número de registros a omitir
        limit: Número máximo de registros a retornar
        db: Sesión de base de datos
    
    Returns:
        Lista de tareas que coinciden con los filtros
    """
    try:
        query = db.query(Task)
        
        if status:
            query = query.filter(Task.status == status)
            logger.debug(f"Filtrando por status: {status}")
        
        if priority:
            query = query.filter(Task.priority == priority)
            logger.debug(f"Filtrando por priority: {priority}")
        
        if search:
            search_pattern = f"%{search}%"
            query = query.filter(
                (Task.title.like(search_pattern)) | 
                (Task.description.like(search_pattern))
            )
            logger.debug(f"Buscando: {search}")
        
        tasks = query.order_by(Task.created_at.desc()).offset(skip).limit(limit).all()
        
        logger.info(f"Obtenidas {len(tasks)} tareas")
        return tasks
    
    except Exception as e:
        logger.error(f"Error al obtener tareas: {str(e)}")
        raise HTTPException(status_code=500, detail="Error al obtener tareas")


@router.post("/tasks", response_model=TaskResponse, status_code=201)
async def create_task(task: TaskCreate, db: Session = Depends(get_db)):
    """
    Crea una nueva tarea
    
    Args:
        task: Datos de la tarea a crear
        db: Sesión de base de datos
    
    Returns:
        Tarea creada con su ID asignado
    """
    try:
        db_task = Task(**task.dict())
        db.add(db_task)
        db.commit()
        db.refresh(db_task)
        
        logger.info(f"Tarea creada exitosamente: ID={db_task.id}, title='{db_task.title}'")
        return db_task
    
    except Exception as e:
        db.rollback()
        logger.error(f"Error al crear tarea: {str(e)}")
        raise HTTPException(status_code=500, detail="Error al crear tarea")


@router.get("/tasks/stats")
async def get_statistics(db: Session = Depends(get_db)):
    """
    Obtiene estadísticas agregadas de tareas
    
    Args:
        db: Sesión de base de datos
    
    Returns:
        Diccionario con métricas de tareas
    """
    try:
        total = db.query(Task).count()
        completed = db.query(Task).filter(Task.status == "completed").count()
        pending = db.query(Task).filter(Task.status == "pending").count()
        in_progress = db.query(Task).filter(Task.status == "in_progress").count()
        
        by_priority = db.query(
            Task.priority,
            func.count(Task.id)
        ).group_by(Task.priority).all()
        
        priority_stats = {priority: count for priority, count in by_priority}
        
        completion_rate = (completed / total * 100) if total > 0 else 0
        
        stats = {
            "total": total,
            "completed": completed,
            "pending": pending,
            "in_progress": in_progress,
            "completion_rate": round(completion_rate, 2),
            "by_priority": {
                "low": priority_stats.get("low", 0),
                "medium": priority_stats.get("medium", 0),
                "high": priority_stats.get("high", 0)
            }
        }
        
        logger.info(f"Estadísticas calculadas: total={total}, completed={completed}")
        return stats
    
    except Exception as e:
        logger.error(f"Error al obtener estadísticas: {str(e)}")
        raise HTTPException(status_code=500, detail="Error al obtener estadísticas")


@router.get("/tasks/{task_id}", response_model=TaskResponse)
async def get_task(task_id: int, db: Session = Depends(get_db)):
    """
    Obtiene una tarea específica por ID
    
    Args:
        task_id: ID de la tarea a buscar
        db: Sesión de base de datos
    
    Returns:
        Tarea encontrada
    
    Raises:
        HTTPException: Si la tarea no existe
    """
    try:
        task = db.query(Task).filter(Task.id == task_id).first()
        
        if not task:
            logger.warning(f"Tarea no encontrada: ID={task_id}")
            raise HTTPException(status_code=404, detail="Tarea no encontrada")
        
        logger.debug(f"Tarea obtenida: ID={task_id}")
        return task
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error al obtener tarea {task_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Error al obtener tarea")


@router.put("/tasks/{task_id}", response_model=TaskResponse)
async def update_task(task_id: int, task_update: TaskUpdate, db: Session = Depends(get_db)):
    """
    Actualiza una tarea existente
    
    Args:
        task_id: ID de la tarea a actualizar
        task_update: Datos a actualizar (solo campos proporcionados)
        db: Sesión de base de datos
    
    Returns:
        Tarea actualizada
    
    Raises:
        HTTPException: Si la tarea no existe
    """
    try:
        db_task = db.query(Task).filter(Task.id == task_id).first()
        
        if not db_task:
            logger.warning(f"Tarea no encontrada para actualizar: ID={task_id}")
            raise HTTPException(status_code=404, detail="Tarea no encontrada")
        
        update_data = task_update.dict(exclude_unset=True)
        
        for field, value in update_data.items():
            setattr(db_task, field, value)
        
        db_task.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(db_task)
        
        logger.info(f"Tarea actualizada: ID={task_id}, campos={list(update_data.keys())}")
        return db_task
    
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error al actualizar tarea {task_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Error al actualizar tarea")


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db: Session = Depends(get_db)):
    """
    Elimina una tarea
    
    Args:
        task_id: ID de la tarea a eliminar
        db: Sesión de base de datos
    
    Returns:
        Mensaje de confirmación
    
    Raises:
        HTTPException: Si la tarea no existe
    """
    try:
        db_task = db.query(Task).filter(Task.id == task_id).first()
        
        if not db_task:
            logger.warning(f"Tarea no encontrada para eliminar: ID={task_id}")
            raise HTTPException(status_code=404, detail="Tarea no encontrada")
        
        db.delete(db_task)
        db.commit()
        
        logger.info(f"Tarea eliminada exitosamente: ID={task_id}")
        return {"message": "Tarea eliminada exitosamente", "id": task_id}
    
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"Error al eliminar tarea {task_id}: {str(e)}")
        raise HTTPException(status_code=500, detail="Error al eliminar tarea")


logger.info("Router de tareas configurado correctamente")