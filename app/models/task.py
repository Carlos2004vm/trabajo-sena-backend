"""
Modelo de datos para tareas
"""
import logging
from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field
from sqlalchemy import Column, Integer, String, Text, DateTime, Index
from sqlalchemy.sql import func

from app.database import Base

logger = logging.getLogger(__name__)


class Task(Base):
    """
    Modelo de tarea para el sistema de gestión
    
    Attributes:
        id: Identificador único autoincremental
        title: Título de la tarea (máximo 200 caracteres)
        description: Descripción detallada opcional
        status: Estado actual (pending, in_progress, completed)
        priority: Nivel de prioridad (low, medium, high)
        created_at: Timestamp de creación automático
        updated_at: Timestamp de última actualización automático
        due_date: Fecha límite opcional
    """
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    title = Column(String(200), nullable=False, index=True)
    description = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    priority = Column(String(10), nullable=False, default="medium")
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow, server_default=func.now())
    due_date = Column(DateTime, nullable=True)

    __table_args__ = (
        Index('ix_task_status_priority', 'status', 'priority'),
    )

    def __repr__(self):
        return f"<Task(id={self.id}, title='{self.title}', status='{self.status}')>"

    def to_dict(self):
        """Convierte el objeto Task a diccionario"""
        return {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "status": self.status,
            "priority": self.priority,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "due_date": self.due_date.isoformat() if self.due_date else None
        }


# Modelos Pydantic para validación y serialización

class TaskBase(BaseModel):
    """Modelo base con campos comunes"""
    title: str = Field(..., min_length=1, max_length=200, description="Título de la tarea")
    description: Optional[str] = Field(None, description="Descripción detallada")
    status: str = Field(default="pending", pattern="^(pending|in_progress|completed)$")
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    due_date: Optional[datetime] = Field(None, description="Fecha límite")


class TaskCreate(TaskBase):
    """Modelo para crear una tarea"""
    pass


class TaskUpdate(BaseModel):
    """Modelo para actualizar una tarea (todos los campos opcionales)"""
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    status: Optional[str] = Field(None, pattern="^(pending|in_progress|completed)$")
    priority: Optional[str] = Field(None, pattern="^(low|medium|high)$")
    due_date: Optional[datetime] = None


class TaskResponse(BaseModel):
    """Modelo para respuestas de tareas"""
    id: int
    title: str
    description: Optional[str]
    status: str
    priority: str
    created_at: datetime
    updated_at: datetime
    due_date: Optional[datetime]

    class Config:
        from_attributes = True  # Para SQLAlchemy 2.0+
        orm_mode = True  # Para compatibilidad con versiones anteriores


logger.info("Modelo Task y esquemas Pydantic definidos correctamente")