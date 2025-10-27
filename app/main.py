"""
Aplicación principal FastAPI con Socket.IO para tiempo real
"""
import os
import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv
from app.database import init_db
from app.routes import tasks

# Cargar variables de entorno
load_dotenv()

# Crear instancia de Socket.IO
sio = socketio.AsyncServer(
    async_mode='asgi',
    cors_allowed_origins=os.getenv("CORS_ORIGINS", "http://localhost:4200").split(","),
    logger=True,
    engineio_logger=False
)

# Crear aplicación FastAPI
app = FastAPI(
    title="SENA Tasks API",
    description="API para gestión de tareas con actualización en tiempo real",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)

# Configurar CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:4200").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Incluir routers
app.include_router(tasks.router, prefix="/api")


@app.on_event("startup")
async def startup_event():
    """Inicializar base de datos al arrancar"""
    init_db()
    print("✅ Base de datos inicializada")
    print("✅ Socket.IO configurado")


@app.get("/")
async def root():
    """Endpoint raíz"""
    return {
        "message": "SENA Tasks API",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "running"
    }


@app.get("/health")
async def health():
    """Health check"""
    return {"status": "healthy"}


# ==============================================================================
# SOCKET.IO EVENTS
# ==============================================================================

@sio.event
async def connect(sid, environ):
    """Cliente se conecta"""
    print(f"🔌 Cliente conectado: {sid}")
    await sio.emit('connected', {'message': 'Conectado al servidor'}, room=sid)


@sio.event
async def disconnect(sid):
    """Cliente se desconecta"""
    print(f"🔌 Cliente desconectado: {sid}")


@sio.event
async def task_created(sid, data):
    """Notificar a todos cuando se crea una tarea"""
    print(f"📝 Tarea creada: {data}")
    await sio.emit('task_created', data, skip_sid=sid)


@sio.event
async def task_updated(sid, data):
    """Notificar a todos cuando se actualiza una tarea"""
    print(f"✏️ Tarea actualizada: {data}")
    await sio.emit('task_updated', data, skip_sid=sid)


@sio.event
async def task_deleted(sid, data):
    """Notificar a todos cuando se elimina una tarea"""
    print(f"🗑️ Tarea eliminada: {data}")
    await sio.emit('task_deleted', data, skip_sid=sid)


# Combinar FastAPI con Socket.IO
socket_app = socketio.ASGIApp(
    socketio_server=sio,
    other_asgi_app=app,
    socketio_path='/socket.io'
)


# Exportar la aplicación combinada
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:socket_app",
        host="0.0.0.0",
        port=int(os.getenv("BACKEND_PORT", 8000)),
        reload=True
    )