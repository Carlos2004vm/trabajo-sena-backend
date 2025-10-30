"""
Rutas para la gestión de tareas SENA
"""
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from app.database import get_db
from app.models.task import Task, TaskCreate, TaskUpdate, TaskResponse
from app.logging_config import logger
from app.response_formatter import ResponseFormatter
from app.response_codes import ResponseCode

router = APIRouter()


@router.get("/tasks/stats")
async def get_statistics(db: Session = Depends(get_db)):
    """
    Obtiene estadísticas agregadas de las tareas
    
    Returns:
        Respuesta formateada con estadísticas
    """
    try:
        total = db.query(Task).count()
        completed = db.query(Task).filter(Task.status == "completed").count()
        pending = db.query(Task).filter(Task.status == "pending").count()
        in_progress = db.query(Task).filter(Task.status == "in_progress").count()
        
        completion_rate = round((completed / total * 100), 2) if total > 0 else 0
        
        priority_stats = {
            "low": db.query(Task).filter(Task.priority == "low").count(),
            "medium": db.query(Task).filter(Task.priority == "medium").count(),
            "high": db.query(Task).filter(Task.priority == "high").count()
        }
        
        stats = {
            "total": total,
            "completed": completed,
            "pending": pending,
            "in_progress": in_progress,
            "completion_rate": completion_rate,
            "by_priority": priority_stats
        }
        
        logger.info(f"Estadísticas obtenidas: {total} tareas totales")
        
        return ResponseFormatter.success(
            code=ResponseCode.STATS_RETRIEVED,
            data=stats,
            http_status=200
        )
    
    except Exception as e:
        logger.error(f"Error al obtener estadísticas: {str(e)}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            http_status=500
        )


@router.get("/tasks", response_model=List[TaskResponse])
async def get_tasks(
    status: Optional[str] = Query(None, regex="^(pending|in_progress|completed)$"),
    priority: Optional[str] = Query(None, regex="^(low|medium|high)$"),
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """
    Obtiene lista de tareas con filtros opcionales
    
    Args:
        status: Filtrar por estado
        priority: Filtrar por prioridad
        search: Buscar en título y descripción
        db: Sesión de base de datos
    
    Returns:
        Lista de tareas filtradas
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
        
        tasks = query.order_by(Task.created_at.desc()).all()
        
        logger.info(f"Obtenidas {len(tasks)} tareas")
        
        return [TaskResponse.from_orm(task) for task in tasks]
    
    except Exception as e:
        logger.error(f"Error al obtener tareas: {str(e)}")
        raise HTTPException(status_code=500, detail="Error al obtener tareas")


@router.post("/tasks")
async def create_task(task: TaskCreate, db: Session = Depends(get_db)):
    """
    Crea una nueva tarea
    
    Args:
        task: Datos de la tarea a crear
        db: Sesión de base de datos
    
    Returns:
        Respuesta formateada con la tarea creada
    """
    try:
        db_task = Task(
            title=task.title,
            description=task.description,
            status=task.status,
            priority=task.priority,
            due_date=task.due_date
        )
        
        db.add(db_task)
        db.commit()
        db.refresh(db_task)
        
        logger.info(f"Tarea creada: ID={db_task.id}, título='{db_task.title}'")
        
        return ResponseFormatter.success(
            code=ResponseCode.TASK_CREATED,
            data=TaskResponse.from_orm(db_task).dict(),
            http_status=201,
            title=db_task.title,
            id=db_task.id
        )
    
    except Exception as e:
        db.rollback()
        logger.error(f"Error al crear tarea: {str(e)}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            http_status=500
        )


@router.delete("/tasks/all")
async def delete_all_tasks(db: Session = Depends(get_db)):
    """
    Elimina TODAS las tareas de la base de datos y reinicia el contador de IDs.
    
    PRECAUCIÓN: Esta acción es irreversible y eliminará todas las tareas.
    También reiniciará el auto-increment para que los nuevos IDs empiecen desde 1.
    
    Args:
        db (Session): Sesión de base de datos
        
    Returns:
        Response: Respuesta parametrizada con número de tareas eliminadas
    """
    try:
        from sqlalchemy import text
        
        # Contar tareas antes de eliminar
        count = db.query(Task).count()
        
        if count == 0:
            # Si no hay tareas, igual reiniciar el auto-increment (MySQL/MariaDB)
            db.execute(text("ALTER TABLE tasks AUTO_INCREMENT = 1"))
            db.commit()
            return ResponseFormatter.success(
                code=ResponseCode.SUCCESS,
                data={"deleted_count": 0},
                message="No hay tareas para eliminar. Contador de IDs reiniciado."
            )
        
        # Eliminar todas las tareas
        db.query(Task).delete()
        
        # IMPORTANTE: Reiniciar el auto-increment en MySQL/MariaDB
        # Esto hace que el próximo ID sea 1
        db.execute(text("ALTER TABLE tasks AUTO_INCREMENT = 1"))
        
        db.commit()
        
        logger.info(f"✓ Eliminadas {count} tareas y reiniciado contador de IDs")
        
        return ResponseFormatter.success(
            code=ResponseCode.SUCCESS,
            data={"deleted_count": count},
            message=f"✓ {count} tareas eliminadas y contador de IDs reiniciado"
        )
        
    except Exception as e:
        db.rollback()
        logger.error(f"Error eliminando todas las tareas: {e}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            message=f"Error eliminando tareas: {str(e)}",
            http_status=500
        )


@router.get("/tasks/{task_id}")
async def get_task(task_id: int, db: Session = Depends(get_db)):
    """
    Obtiene una tarea por su ID
    
    Args:
        task_id: ID de la tarea
        db: Sesión de base de datos
    
    Returns:
        Respuesta formateada con la tarea encontrada
    """
    try:
        task = db.query(Task).filter(Task.id == task_id).first()
        
        if not task:
            logger.warning(f"Tarea no encontrada: ID={task_id}")
            return ResponseFormatter.error(
                code=ResponseCode.TASK_NOT_FOUND,
                http_status=404,
                id=task_id
            )
        
        logger.info(f"Tarea encontrada: ID={task_id}")
        
        return ResponseFormatter.success(
            code=ResponseCode.TASK_FOUND,
            data=TaskResponse.from_orm(task).dict(),
            http_status=200,
            id=task_id
        )
    
    except Exception as e:
        logger.error(f"Error al obtener tarea {task_id}: {str(e)}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            http_status=500
        )


@router.put("/tasks/{task_id}")
async def update_task(task_id: int, task_update: TaskUpdate, db: Session = Depends(get_db)):
    """
    Actualiza una tarea existente
    
    Args:
        task_id: ID de la tarea
        task_update: Datos a actualizar
        db: Sesión de base de datos
    
    Returns:
        Respuesta formateada con la tarea actualizada
    """
    try:
        db_task = db.query(Task).filter(Task.id == task_id).first()
        
        if not db_task:
            logger.warning(f"Tarea no encontrada para actualizar: ID={task_id}")
            return ResponseFormatter.error(
                code=ResponseCode.TASK_NOT_FOUND,
                http_status=404,
                id=task_id
            )
        
        update_data = task_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_task, field, value)
        
        db.commit()
        db.refresh(db_task)
        
        logger.info(f"Tarea actualizada: ID={task_id}")
        
        return ResponseFormatter.success(
            code=ResponseCode.TASK_UPDATED,
            data=TaskResponse.from_orm(db_task).dict(),
            http_status=200,
            id=task_id
        )
    
    except Exception as e:
        db.rollback()
        logger.error(f"Error al actualizar tarea {task_id}: {str(e)}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            http_status=500
        )


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int, db: Session = Depends(get_db)):
    """
    Elimina una tarea
    
    Args:
        task_id: ID de la tarea a eliminar
        db: Sesión de base de datos
    
    Returns:
        Respuesta formateada confirmando la eliminación
    """
    try:
        db_task = db.query(Task).filter(Task.id == task_id).first()
        
        if not db_task:
            logger.warning(f"Tarea no encontrada para eliminar: ID={task_id}")
            return ResponseFormatter.error(
                code=ResponseCode.TASK_NOT_FOUND,
                http_status=404,
                id=task_id
            )
        
        task_title = db_task.title
        
        db.delete(db_task)
        db.commit()
        
        logger.info(f"Tarea eliminada: ID={task_id}, título='{task_title}'")
        
        return ResponseFormatter.success(
            code=ResponseCode.TASK_DELETED,
            data={"id": task_id, "title": task_title},
            http_status=200,
            title=task_title,
            id=task_id
        )
    
    except Exception as e:
        db.rollback()
        logger.error(f"Error al eliminar tarea {task_id}: {str(e)}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            http_status=500
        )