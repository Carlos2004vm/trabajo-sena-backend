# SENA Tasks Backend

API REST con FastAPI y Socket.IO para gestión de tareas con actualización en tiempo real.

## Tecnologías

- **FastAPI** - Framework web moderno
- **Socket.IO** - Comunicación en tiempo real
- **MySQL 8** - Base de datos relacional
- **SQLAlchemy** - ORM para Python
- **Docker** - Contenedorización

## Requisitos

- Docker
- Docker Compose

## Instalación

### 1. Levantar servicios
```bash
docker-compose up -d
```

### 2. Verificar que está funcionando
- API: http://localhost:8000
- Documentación: http://localhost:8000/docs
- Health check: http://localhost:8000/health

## Endpoints

### Tareas
- `GET /api/tasks` - Listar tareas
- `GET /api/tasks/{id}` - Obtener tarea
- `POST /api/tasks` - Crear tarea
- `PUT /api/tasks/{id}` - Actualizar tarea
- `DELETE /api/tasks/{id}` - Eliminar tarea
- `PATCH /api/tasks/{id}/complete` - Completar tarea
- `PATCH /api/tasks/{id}/incomplete` - Marcar como pendiente

### Estadísticas
- `GET /api/tasks/stats` - Obtener estadísticas

## Socket.IO Events

- `connected` - Confirmación de conexión
- `task_created` - Nueva tarea creada
- `task_updated` - Tarea actualizada
- `task_deleted` - Tarea eliminada