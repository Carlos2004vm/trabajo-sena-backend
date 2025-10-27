"""
Módulo de modelos de datos
"""
import logging

from app.models.task import Task

logger = logging.getLogger(__name__)

__all__ = ["Task"]

logger.debug("Módulo de modelos importado correctamente")