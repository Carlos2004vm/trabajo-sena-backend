"""
Códigos de respuesta personalizados y mensajes parametrizados
"""
from enum import Enum
from typing import Dict

class ResponseCode(str, Enum):
    """Códigos de respuesta de la aplicación"""
    
    # Success codes (2xx)
    SUCCESS = "SUCCESS"
    CREATED = "CREATED"
    UPDATED = "UPDATED"
    DELETED = "DELETED"
    
    # Task specific codes
    TASK_CREATED = "TASK_CREATED"
    TASK_UPDATED = "TASK_UPDATED"
    TASK_DELETED = "TASK_DELETED"
    TASK_FOUND = "TASK_FOUND"
    TASKS_LISTED = "TASKS_LISTED"
    STATS_RETRIEVED = "STATS_RETRIEVED"
    
    # Client error codes (4xx)
    BAD_REQUEST = "BAD_REQUEST"
    NOT_FOUND = "NOT_FOUND"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    DUPLICATE_ENTRY = "DUPLICATE_ENTRY"
    
    # Task specific errors
    TASK_NOT_FOUND = "TASK_NOT_FOUND"
    INVALID_STATUS = "INVALID_STATUS"
    INVALID_PRIORITY = "INVALID_PRIORITY"
    
    # Server error codes (5xx)
    INTERNAL_ERROR = "INTERNAL_ERROR"
    DATABASE_ERROR = "DATABASE_ERROR"


class ResponseMessage:
    """Mensajes parametrizados para respuestas"""
    
    MESSAGES: Dict[str, str] = {
        # Success messages
        ResponseCode.TASK_CREATED: "Tarea '{title}' creada exitosamente con ID {id}",
        ResponseCode.TASK_UPDATED: "Tarea con ID {id} actualizada exitosamente",
        ResponseCode.TASK_DELETED: "Tarea '{title}' (ID: {id}) eliminada exitosamente",
        ResponseCode.TASK_FOUND: "Tarea con ID {id} encontrada",
        ResponseCode.TASKS_LISTED: "Se encontraron {count} tareas",
        ResponseCode.STATS_RETRIEVED: "Estadísticas obtenidas exitosamente",
        
        # Error messages
        ResponseCode.TASK_NOT_FOUND: "No se encontró la tarea con ID {id}",
        ResponseCode.VALIDATION_ERROR: "Error de validación en los datos enviados",
        ResponseCode.INVALID_STATUS: "Estado '{status}' no es válido. Valores permitidos: pending, in_progress, completed",
        ResponseCode.INVALID_PRIORITY: "Prioridad '{priority}' no es válida. Valores permitidos: low, medium, high",
        ResponseCode.BAD_REQUEST: "La solicitud contiene datos inválidos",
        ResponseCode.INTERNAL_ERROR: "Error interno del servidor. Por favor intente nuevamente",
        ResponseCode.DATABASE_ERROR: "Error al acceder a la base de datos",
    }
    
    @classmethod
    def get(cls, code: ResponseCode, **params) -> str:
        """
        Obtiene el mensaje formateado con parámetros
        
        Args:
            code: Código de respuesta
            **params: Parámetros para formatear el mensaje
        
        Returns:
            Mensaje formateado
        """
        template = cls.MESSAGES.get(code, "Operación completada")
        try:
            return template.format(**params)
        except KeyError:
            return template

