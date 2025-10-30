"""
Aplicación principal FastAPI para el sistema de gestión de tareas
"""
import logging
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app.logging_config import logger  # Importar logger directamente
from app.database import engine, Base, get_db
from app.routes import tasks, excel_upload  # AGREGADO: excel_upload

# Ya no necesitamos llamar a setup_logging(), se ejecuta al importar

app = FastAPI(
    title="SENA Tasks API",
    version="1.0.0",
    description="API REST para gestión de tareas del sistema SENA"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def startup_event():
    """Evento ejecutado al iniciar la aplicación"""
    logger.info("Iniciando aplicación SENA Tasks API...")
    try:
        from app.models.task import Task
        Base.metadata.create_all(bind=engine)
        logger.info("Tablas de base de datos verificadas/creadas correctamente")
    except Exception as e:
        logger.error(f"Error al crear tablas: {str(e)}")
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """Evento ejecutado al cerrar la aplicación"""
    logger.info("Cerrando aplicación SENA Tasks API...")
    engine.dispose()
    logger.info("Conexiones de base de datos cerradas correctamente")


@app.get("/")
async def root():
    """Endpoint raíz con información de la API"""
    return {
        "message": "SENA Tasks API",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "running"
    }


@app.get("/health")
async def health_check(db: Session = Depends(get_db)):
    """Endpoint para verificar estado de la aplicación y conexión a BD"""
    try:
        db.execute("SELECT 1")
        logger.debug("Health check exitoso")
        return {
            "status": "healthy",
            "database": "connected"
        }
    except Exception as e:
        logger.error(f"Health check fallido: {str(e)}")
        return {
            "status": "unhealthy",
            "database": "disconnected",
            "error": str(e)
        }


# Incluir routers
app.include_router(tasks.router, prefix="/api", tags=["tasks"])
app.include_router(excel_upload.router, prefix="/api", tags=["excel"])  # AGREGADO

logger.info("API configurada correctamente con todos los endpoints")