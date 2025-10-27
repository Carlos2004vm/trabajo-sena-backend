"""
Schemas de Pydantic para validación de datos
"""
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime
from enum import Enum


class PriorityEnum(str, Enum):
    """Enum para prioridades"""
    low = "low"
    medium = "medium"
    high = "high"


class TaskBase(BaseModel):
    """Schema base de tarea"""
    title: str = Field(..., min_length=1, max_length=200, description="Título de la tarea")
    description: Optional[str] = Field(None, description="Descripción de la tarea")
    priority: PriorityEnum = Field(default=PriorityEnum.medium, description="Prioridad de la tarea")
    due_date: Optional[datetime] = Field(None, description="Fecha límite")


class TaskCreate(TaskBase):
    """Schema para crear tarea"""
    pass


class TaskUpdate(BaseModel):
    """Schema para actualizar tarea"""
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    priority: Optional[PriorityEnum] = None
    due_date: Optional[datetime] = None
    is_completed: Optional[bool] = None


class TaskResponse(TaskBase):
    """Schema de respuesta de tarea"""
    id: int
    is_completed: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TaskStats(BaseModel):
    """Schema para estadísticas de tareas"""
    total: int = Field(description="Total de tareas")
    completed: int = Field(description="Tareas completadas")
    pending: int = Field(description="Tareas pendientes")
    by_priority: dict = Field(description="Tareas por prioridad")
    due_soon: int = Field(description="Tareas por vencer (próximos 3 días)")