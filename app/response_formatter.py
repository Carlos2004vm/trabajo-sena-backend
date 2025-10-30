"""
Formateador de respuestas HTTP estandarizadas
"""
from datetime import datetime
from typing import Any, Optional, Dict, List
from pydantic import BaseModel

from app.response_codes import ResponseCode, ResponseMessage


class ErrorDetail(BaseModel):
    """Detalle de un error de validación"""
    field: str
    message: str
    code: Optional[str] = None


class ApiResponse(BaseModel):
    """Modelo de respuesta estándar de la API"""
    success: bool
    code: str
    message: str
    data: Optional[Any] = None
    errors: Optional[List[ErrorDetail]] = None
    meta: Dict[str, Any] = {}
    timestamp: str
    
    class Config:
        arbitrary_types_allowed = True


class ResponseFormatter:
    """Clase para formatear respuestas de manera consistente"""
    
    @staticmethod
    def success(
        code: ResponseCode,
        data: Any = None,
        message: Optional[str] = None,
        http_status: int = 200,
        **message_params
    ) -> Dict[str, Any]:
        """
        Crea una respuesta exitosa
        
        Args:
            code: Código de respuesta
            data: Datos a retornar
            message: Mensaje personalizado (opcional)
            http_status: Código HTTP
            **message_params: Parámetros para el mensaje
        
        Returns:
            Diccionario con la respuesta formateada
        """
        if message is None:
            message = ResponseMessage.get(code, **message_params)
        
        response = ApiResponse(
            success=True,
            code=code.value,
            message=message,
            data=data,
            meta={
                "http_status": http_status,
                "version": "1.0"
            },
            timestamp=datetime.utcnow().isoformat()
        )
        
        return response.dict(exclude_none=True)
    
    @staticmethod
    def error(
        code: ResponseCode,
        message: Optional[str] = None,
        errors: Optional[List[ErrorDetail]] = None,
        http_status: int = 400,
        **message_params
    ) -> Dict[str, Any]:
        """
        Crea una respuesta de error
        
        Args:
            code: Código de error
            message: Mensaje personalizado (opcional)
            errors: Lista de errores detallados
            http_status: Código HTTP
            **message_params: Parámetros para el mensaje
        
        Returns:
            Diccionario con la respuesta de error formateada
        """
        if message is None:
            message = ResponseMessage.get(code, **message_params)
        
        response = ApiResponse(
            success=False,
            code=code.value,
            message=message,
            errors=errors,
            meta={
                "http_status": http_status,
                "version": "1.0"
            },
            timestamp=datetime.utcnow().isoformat()
        )
        
        return response.dict(exclude_none=True)
