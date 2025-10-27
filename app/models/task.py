"""
Modelo de datos para tareas
"""
import logging
from sqlalchemy import Column, Integer, String, Text, DateTime, Index
from sqlalchemy.sql import func
from datetime import datetime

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


logger.info("Modelo Task definido correctamente")