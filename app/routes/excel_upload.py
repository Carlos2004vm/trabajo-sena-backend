"""
Módulo de carga masiva de archivos Excel con WebSocket y control de concurrencia.

Este módulo proporciona endpoints para:
- Subir archivos Excel de manera segura
- Visualizar hojas disponibles en el archivo
- Previsualizar datos antes de la carga
- Procesar e insertar datos masivos en la base de datos
- Monitorear progreso en tiempo real mediante WebSocket
"""

import os
import uuid
import asyncio
import pandas as pd
from typing import List, Dict, Any, Optional, Tuple
from fastapi import (
    APIRouter, 
    UploadFile, 
    File, 
    WebSocket, 
    WebSocketDisconnect, 
    Depends, 
    HTTPException, 
    BackgroundTasks,
    status
)
from sqlalchemy.orm import Session
from datetime import datetime

from app.database import get_db
from app.models.task import Task
from app.logging_config import logger
from app.response_formatter import ResponseFormatter
from app.response_codes import ResponseCode

# ========================================
# CONFIGURACIÓN DEL ROUTER
# ========================================

router = APIRouter()

# ========================================
# VARIABLES GLOBALES DE CONTROL
# ========================================

# Diccionario de conexiones WebSocket activas
# Clave: session_id, Valor: WebSocket connection
active_connections: Dict[str, WebSocket] = {}

# Contador de cargas activas simultáneas
active_uploads: int = 0

# Límite máximo de cargas simultáneas permitidas
MAX_CONCURRENT_UPLOADS = 5


# ========================================
# CLASE PROCESADOR DE EXCEL
# ========================================

class ExcelProcessor:
    """
    Procesador de archivos Excel para carga masiva y validación.
    
    Esta clase maneja todas las operaciones relacionadas con archivos Excel:
    - Validación de archivos
    - Lectura de hojas
    - Validación de esquema
    - Procesamiento y carga masiva en BD
    - Envío de progreso por WebSocket
    
    Attributes:
        BATCH_SIZE (int): Tamaño de lote para inserción masiva (5000 registros)
        ALLOWED_EXTENSIONS (set): Extensiones permitidas (.xlsx, .xls)
        MAX_FILE_SIZE (int): Tamaño máximo de archivo en bytes (100 MB)
        REQUIRED_COLUMNS (dict): Columnas requeridas con sus tipos
        OPTIONAL_COLUMNS (dict): Columnas opcionales con sus tipos
        VALID_STATUS (list): Estados válidos para tareas
        VALID_PRIORITY (list): Prioridades válidas para tareas
    """
    
    # Configuración de procesamiento
    BATCH_SIZE = 5000  # Número de registros por lote
    ALLOWED_EXTENSIONS = {'.xlsx', '.xls'}  # Extensiones permitidas
    MAX_FILE_SIZE = 100 * 1024 * 1024  # 100 MB en bytes
    
    # Delays para mejor visualización del progreso (en segundos)
    DELAY_BETWEEN_BATCHES = 0.2  # Delay entre lotes
    DELAY_AFTER_PHASE = 0.5  # Delay después de cada fase importante
    
    # Esquema de validación de columnas
    REQUIRED_COLUMNS = {
        'title': str,      # Título de la tarea (obligatorio)
        'status': str,     # Estado de la tarea (obligatorio)
        'priority': str    # Prioridad de la tarea (obligatorio)
    }
    
    OPTIONAL_COLUMNS = {
        'description': str,  # Descripción de la tarea (opcional)
        'due_date': str      # Fecha límite (opcional)
    }
    
    # Valores válidos para campos enum
    VALID_STATUS = ['pending', 'in_progress', 'completed']
    VALID_PRIORITY = ['low', 'medium', 'high']
    
    @staticmethod
    async def send_progress(session_id: str, progress: int, message: str) -> None:
        """
        Envía actualización de progreso por WebSocket.
        
        Args:
            session_id (str): ID único de la sesión WebSocket
            progress (int): Porcentaje de progreso (0-100)
            message (str): Mensaje descriptivo del progreso
            
        Returns:
            None
            
        Example:
            await ExcelProcessor.send_progress("abc-123", 50, "Procesando...")
        """
        if session_id in active_connections:
            try:
                await active_connections[session_id].send_json({
                    "progress": progress,
                    "message": message,
                    "timestamp": datetime.utcnow().isoformat(),
                    "status": "processing" if progress < 100 else "completed"
                })
                logger.debug(f"Progreso enviado [{session_id}]: {progress}% - {message}")
                # Pequeño delay para que el frontend tenga tiempo de procesar
                await asyncio.sleep(0.1)
            except Exception as e:
                logger.error(f"Error enviando progreso a {session_id}: {e}")
    
    @staticmethod
    def validate_file(filename: str, file_size: int) -> Tuple[bool, str]:
        """
        Valida que el archivo cumpla con los requisitos.
        
        Verifica:
        - Extensión del archivo (.xlsx o .xls)
        - Tamaño del archivo (máximo 100 MB)
        
        Args:
            filename (str): Nombre del archivo a validar
            file_size (int): Tamaño del archivo en bytes
            
        Returns:
            Tuple[bool, str]: (es_válido, mensaje_error_o_éxito)
        """
        # Obtener extensión del archivo
        ext = os.path.splitext(filename)[1].lower()
        
        # Validar extensión
        if ext not in ExcelProcessor.ALLOWED_EXTENSIONS:
            allowed = ', '.join(ExcelProcessor.ALLOWED_EXTENSIONS)
            return False, f"Extensión no permitida. Use {allowed}"
        
        # Validar tamaño
        if file_size > ExcelProcessor.MAX_FILE_SIZE:
            max_mb = ExcelProcessor.MAX_FILE_SIZE / 1024 / 1024
            return False, f"Archivo muy grande. Máximo {max_mb}MB"
        
        return True, "Archivo válido"
    
    @staticmethod
    async def read_excel_sheets(file_path: str) -> List[str]:
        """
        Lee y retorna los nombres de todas las hojas del archivo Excel.
        
        Args:
            file_path (str): Ruta completa del archivo Excel
            
        Returns:
            List[str]: Lista con nombres de las hojas encontradas
            
        Raises:
            HTTPException: Si hay error leyendo el archivo
        """
        try:
            excel_file = pd.ExcelFile(file_path)
            sheets = excel_file.sheet_names
            logger.info(f"Hojas encontradas en '{file_path}': {sheets}")
            return sheets
        except Exception as e:
            logger.error(f"Error leyendo hojas del Excel: {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Error leyendo Excel: {str(e)}"
            )
    
    @staticmethod
    def validate_schema(df: pd.DataFrame) -> Tuple[bool, str, List[str]]:
        """
        Valida que el DataFrame tenga todas las columnas requeridas.
        
        Compara las columnas del DataFrame con el esquema predefinido
        y verifica que estén presentes todas las columnas obligatorias.
        
        Args:
            df (pd.DataFrame): DataFrame a validar
            
        Returns:
            Tuple[bool, str, List[str]]: 
                - bool: True si el esquema es válido
                - str: Mensaje descriptivo
                - List[str]: Lista de columnas faltantes (vacía si válido)
        """
        # Obtener columnas del DataFrame
        df_columns = set(df.columns)
        
        # Obtener columnas requeridas del esquema
        required = set(ExcelProcessor.REQUIRED_COLUMNS.keys())
        
        # Calcular columnas faltantes
        missing = required - df_columns
        
        if missing:
            missing_list = ', '.join(missing)
            return False, f"Faltan columnas requeridas: {missing_list}", list(missing)
        
        return True, "Esquema válido", []
    
    @staticmethod
    async def preview_sheet_data(
        file_path: str, 
        sheet_name: str, 
        rows: int = 100
    ) -> Dict[str, Any]:
        """
        Obtiene un preview de los datos de una hoja específica.
        
        Lee un número limitado de filas (por defecto 100) de la hoja
        especificada y valida el esquema de columnas.
        
        Args:
            file_path (str): Ruta del archivo Excel
            sheet_name (str): Nombre de la hoja a previsualizar
            rows (int, optional): Número máximo de filas a leer. Default: 100
            
        Returns:
            Dict[str, Any]: Diccionario con:
                - columns: Lista de nombres de columnas
                - data: Lista de diccionarios con los datos
                - total_rows_preview: Número de filas en el preview
                - sheet_name: Nombre de la hoja
                - schema_valid: True si el esquema es válido
                - schema_message: Mensaje de validación
                - missing_columns: Columnas faltantes (si hay)
                
        Raises:
            HTTPException: Si hay error leyendo la hoja
        """
        try:
            # Leer Excel con límite de filas
            df = pd.read_excel(file_path, sheet_name=sheet_name, nrows=rows)
            logger.info(f"Preview obtenido: {len(df)} filas de '{sheet_name}'")
            
            # Validar esquema de columnas
            is_valid, message, missing = ExcelProcessor.validate_schema(df)
            
            # Reemplazar valores NaN con None para serialización JSON
            df = df.where(pd.notnull(df), None)
            
            # Preparar respuesta
            preview_data = {
                "columns": df.columns.tolist(),
                "data": df.to_dict(orient='records'),
                "total_rows_preview": len(df),
                "sheet_name": sheet_name,
                "schema_valid": is_valid,
                "schema_message": message,
                "missing_columns": missing
            }
            
            return preview_data
            
        except Exception as e:
            logger.error(f"Error leyendo preview de '{sheet_name}': {e}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Error leyendo hoja: {str(e)}"
            )
    
    @staticmethod
    def validate_row_data(record: Dict) -> Tuple[bool, Optional[str]]:
        """
        Valida un registro individual contra las reglas de negocio.
        
        Verifica que:
        - El título no esté vacío
        - El status sea uno de los valores válidos
        - La prioridad sea una de las valores válidos
        
        Args:
            record (Dict): Diccionario con datos de un registro
            
        Returns:
            Tuple[bool, Optional[str]]: (es_válido, mensaje_error_o_None)
        """
        # Validar título (no puede estar vacío)
        if not record.get('title') or str(record['title']).strip() == '':
            return False, "El campo 'title' es requerido y no puede estar vacío"
        
        # Validar status
        status_value = str(record.get('status', '')).lower()
        if status_value not in ExcelProcessor.VALID_STATUS:
            valid_list = ', '.join(ExcelProcessor.VALID_STATUS)
            return False, f"Status '{status_value}' no válido. Use: {valid_list}"
        
        # Validar priority
        priority_value = str(record.get('priority', '')).lower()
        if priority_value not in ExcelProcessor.VALID_PRIORITY:
            valid_list = ', '.join(ExcelProcessor.VALID_PRIORITY)
            return False, f"Priority '{priority_value}' no válida. Use: {valid_list}"
        
        return True, None
    
    @staticmethod
    async def process_and_insert(
        file_path: str,
        sheet_name: str,
        session_id: str,
        db: Session
    ) -> Dict[str, Any]:
        """
        Procesa y carga masivamente datos del Excel a la base de datos.
        
        Este método realiza:
        1. Lectura completa del archivo Excel
        2. Validación de esquema y datos
        3. Inserción por lotes (bulk insert) optimizada
        4. Envío de progreso en tiempo real por WebSocket
        5. Manejo transaccional con rollback en caso de error
        
        Args:
            file_path (str): Ruta del archivo Excel temporal
            sheet_name (str): Nombre de la hoja a procesar
            session_id (str): ID de sesión para WebSocket
            db (Session): Sesión de base de datos SQLAlchemy
            
        Returns:
            Dict[str, Any]: Resultado del procesamiento con:
                - total_rows: Total de filas leídas
                - inserted: Total de registros insertados
                - sheet_name: Nombre de la hoja procesada
                
        Raises:
            HTTPException: Si hay errores de validación o procesamiento
        """
        global active_uploads
        
        try:
            # Incrementar contador de cargas activas
            active_uploads += 1
            logger.info(f"Iniciando procesamiento [{session_id}]: {sheet_name}")
            
            # ============================
            # FASE 1: LECTURA (0-10%)
            # ============================
            await ExcelProcessor.send_progress(session_id, 0, "🔄 Iniciando carga...")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            await ExcelProcessor.send_progress(session_id, 3, "📂 Abriendo archivo Excel...")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            # Leer Excel completo en memoria
            df = pd.read_excel(file_path, sheet_name=sheet_name)
            total_rows = len(df)
            
            logger.info(f"[{session_id}] {total_rows} registros encontrados en '{sheet_name}'")
            
            await ExcelProcessor.send_progress(
                session_id, 
                7, 
                f"✓ {total_rows:,} registros encontrados"
            )
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            # ============================
            # FASE 2: VALIDACIÓN ESQUEMA (10-15%)
            # ============================
            await ExcelProcessor.send_progress(session_id, 10, "🔍 Validando estructura...")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            is_valid, message, missing = ExcelProcessor.validate_schema(df)
            if not is_valid:
                logger.warning(f"[{session_id}] Esquema inválido: {message}")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=message
                )
            
            await ExcelProcessor.send_progress(session_id, 13, "✓ Estructura validada correctamente")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            # ============================
            # FASE 3: VALIDACIÓN DATOS (15-20%)
            # ============================
            await ExcelProcessor.send_progress(session_id, 15, "🔍 Validando contenido de datos...")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            # Limpiar valores NaN
            df = df.where(pd.notnull(df), None)
            records = df.to_dict(orient='records')
            
            await ExcelProcessor.send_progress(session_id, 17, "🔍 Verificando reglas de negocio...")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            # Validar cada fila
            invalid_rows = []
            for idx, record in enumerate(records):
                is_valid_row, error_msg = ExcelProcessor.validate_row_data(record)
                if not is_valid_row:
                    # Fila en Excel = índice + 2 (header + índice base 0)
                    invalid_rows.append(f"Fila {idx + 2}: {error_msg}")
            
            # Si hay errores, retornar resumen
            if invalid_rows:
                # Mostrar primeros 10 errores
                error_summary = "\n".join(invalid_rows[:10])
                if len(invalid_rows) > 10:
                    error_summary += f"\n... y {len(invalid_rows) - 10} errores más"
                
                logger.warning(f"[{session_id}] {len(invalid_rows)} filas con errores")
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Errores de validación:\n{error_summary}"
                )
            
            await ExcelProcessor.send_progress(session_id, 20, "✓ Todos los datos son válidos")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            # ============================
            # FASE 4: INSERCIÓN MASIVA (20-95%)
            # ============================
            await ExcelProcessor.send_progress(session_id, 22, "💾 Preparando inserción en base de datos...")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            logger.info(f"[{session_id}] Iniciando inserción masiva de {total_rows} registros")
            
            total_inserted = 0
            batch_count = (total_rows + ExcelProcessor.BATCH_SIZE - 1) // ExcelProcessor.BATCH_SIZE
            
            # Procesar por lotes
            for i in range(0, total_rows, ExcelProcessor.BATCH_SIZE):
                batch = records[i:i + ExcelProcessor.BATCH_SIZE]
                batch_num = (i // ExcelProcessor.BATCH_SIZE) + 1
                
                # Preparar datos para bulk insert
                tasks_to_insert = []
                for record in batch:
                    task_data = {
                        'title': str(record.get('title', ''))[:200],  # Truncar a 200 chars
                        'description': str(record.get('description', '')) if record.get('description') else None,
                        'status': str(record.get('status', 'pending')).lower(),
                        'priority': str(record.get('priority', 'medium')).lower(),
                        'due_date': pd.to_datetime(record.get('due_date'), errors='coerce') if record.get('due_date') else None,
                        'created_at': datetime.utcnow(),
                        'updated_at': datetime.utcnow()
                    }
                    tasks_to_insert.append(task_data)
                
                # Ejecutar bulk insert con manejo transaccional
                try:
                    db.bulk_insert_mappings(Task, tasks_to_insert)
                    db.commit()
                    total_inserted += len(batch)
                    
                    # Calcular progreso (20% a 95%)
                    progress = 20 + int((batch_num / batch_count) * 75)
                    
                    await ExcelProcessor.send_progress(
                        session_id,
                        progress,
                        f"💾 Guardando lote {batch_num}/{batch_count} ({total_inserted:,}/{total_rows:,} registros)"
                    )
                    
                    # Delay entre lotes para visualización
                    await asyncio.sleep(ExcelProcessor.DELAY_BETWEEN_BATCHES)
                    
                except Exception as e:
                    db.rollback()
                    logger.error(f"[{session_id}] Error en lote {batch_num}: {e}")
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Error insertando lote {batch_num}: {str(e)}"
                    )
            
            # ============================
            # FASE 5: FINALIZACIÓN (95-100%)
            # ============================
            await ExcelProcessor.send_progress(session_id, 96, "✓ Datos guardados correctamente")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            await ExcelProcessor.send_progress(session_id, 98, "🔄 Finalizando proceso...")
            await asyncio.sleep(ExcelProcessor.DELAY_AFTER_PHASE)
            
            await ExcelProcessor.send_progress(
                session_id, 
                100, 
                f"✅ Carga completada: {total_inserted:,} registros insertados exitosamente"
            )
            
            # Delay final para que el usuario vea el 100%
            await asyncio.sleep(1.0)
            
            logger.info(f"[{session_id}] Procesamiento completado: {total_inserted} registros")
            
            return {
                "total_rows": total_rows,
                "inserted": total_inserted,
                "sheet_name": sheet_name
            }
            
        finally:
            # Siempre decrementar contador (incluso si hay error)
            active_uploads -= 1
            logger.info(f"[{session_id}] Carga finalizada. Cargas activas: {active_uploads}")


# ========================================
# ENDPOINTS DE LA API
# ========================================

@router.websocket("/ws/upload/{session_id}")
async def websocket_upload(websocket: WebSocket, session_id: str):
    """
    WebSocket endpoint para recibir actualizaciones de progreso en tiempo real.
    
    Establece una conexión WebSocket bidireccional que permite:
    - Enviar actualizaciones de progreso al cliente
    - Mantener la conexión activa durante el procesamiento
    - Manejar desconexiones gracefully
    
    Args:
        websocket (WebSocket): Objeto de conexión WebSocket
        session_id (str): ID único de sesión para identificar la conexión
        
    WebSocket Message Format:
        {
            "progress": 50,
            "message": "Procesando...",
            "timestamp": "2025-10-29T10:30:00.000Z",
            "status": "processing"
        }
    
    Raises:
        WebSocketDisconnect: Cuando el cliente cierra la conexión
    """
    # Aceptar conexión WebSocket
    await websocket.accept()
    
    # Registrar conexión en diccionario global
    active_connections[session_id] = websocket
    logger.info(f"✓ WebSocket conectado: {session_id}")
    
    try:
        # Mantener conexión activa (esperar mensajes del cliente)
        while True:
            await websocket.receive_text()
            
    except WebSocketDisconnect:
        # Limpiar conexión al desconectar
        if session_id in active_connections:
            del active_connections[session_id]
        logger.info(f"✗ WebSocket desconectado: {session_id}")


@router.get(
    "/upload/status",
    summary="Verificar disponibilidad de carga",
    description="Consulta si hay cupo disponible para iniciar una nueva carga",
    response_description="Estado actual del sistema de cargas",
    tags=["Excel Upload"]
)
async def upload_status():
    """
    Verifica si hay cupo disponible para cargar archivos.
    
    Retorna el estado actual del sistema de cargas masivas,
    incluyendo número de cargas activas y disponibilidad.
    
    Returns:
        Response: Respuesta parametrizada con:
            - available (bool): True si hay cupo disponible
            - active_uploads (int): Número de cargas activas
            - max_uploads (int): Límite máximo configurado
            - queue_position (int|None): Posición en cola si no hay cupo
    """
    # Verificar disponibilidad
    available = active_uploads < MAX_CONCURRENT_UPLOADS
    
    # Calcular posición en cola (si aplica)
    queue_position = None if available else (active_uploads - MAX_CONCURRENT_UPLOADS + 1)
    
    logger.debug(f"Status consultado: {active_uploads}/{MAX_CONCURRENT_UPLOADS} cargas activas")
    
    return ResponseFormatter.success(
        code=ResponseCode.SUCCESS,
        data={
            "available": available,
            "active_uploads": active_uploads,
            "max_uploads": MAX_CONCURRENT_UPLOADS,
            "queue_position": queue_position
        }
    )


@router.post(
    "/upload/excel",
    summary="Subir archivo Excel",
    description="Sube un archivo Excel y retorna las hojas disponibles para procesar",
    response_description="Información del archivo subido y hojas encontradas",
    tags=["Excel Upload"],
    status_code=status.HTTP_200_OK
)
async def upload_excel(file: UploadFile = File(..., description="Archivo Excel (.xlsx o .xls)")):
    """
    Sube un archivo Excel y retorna las hojas disponibles.
    
    Proceso:
    1. Valida extensión y tamaño del archivo
    2. Verifica cupo de cargas simultáneas
    3. Guarda archivo temporalmente
    4. Lee hojas disponibles
    5. Retorna información del archivo
    
    Args:
        file (UploadFile): Archivo Excel subido
        
    Returns:
        Response: Respuesta parametrizada con información del archivo
        
    Raises:
        HTTPException 400: Si archivo inválido
        HTTPException 429: Si no hay cupo disponible
        HTTPException 500: Error interno del servidor
    """
    # Verificar cupo disponible
    if active_uploads >= MAX_CONCURRENT_UPLOADS:
        logger.warning(f"Carga rechazada: límite alcanzado ({MAX_CONCURRENT_UPLOADS})")
        return ResponseFormatter.error(
            code=ResponseCode.BAD_REQUEST,
            message=f"Límite de cargas simultáneas alcanzado ({MAX_CONCURRENT_UPLOADS}). Intente más tarde.",
            http_status=429
        )
    
    try:
        # Leer contenido del archivo
        content = await file.read()
        file_size = len(content)
        
        # Validar archivo
        is_valid, message = ExcelProcessor.validate_file(file.filename, file_size)
        if not is_valid:
            logger.warning(f"Archivo rechazado '{file.filename}': {message}")
            return ResponseFormatter.error(
                code=ResponseCode.VALIDATION_ERROR,
                message=message,
                http_status=400
            )
        
        # Crear directorio temporal si no existe
        upload_dir = "uploads/temp"
        os.makedirs(upload_dir, exist_ok=True)
        
        # Generar session_id único
        session_id = str(uuid.uuid4())
        
        # Construir ruta del archivo temporal
        file_path = os.path.join(upload_dir, f"{session_id}_{file.filename}")
        
        # Guardar archivo
        with open(file_path, "wb") as f:
            f.write(content)
        
        logger.info(f"Archivo guardado: {file_path}")
        
        # Leer hojas disponibles
        sheets = await ExcelProcessor.read_excel_sheets(file_path)
        
        logger.info(f"✓ Archivo '{file.filename}' procesado. Sesión: {session_id}, Hojas: {len(sheets)}")
        
        return ResponseFormatter.success(
            code=ResponseCode.SUCCESS,
            data={
                "session_id": session_id,
                "file_path": file_path,
                "filename": file.filename,
                "sheets": sheets,
                "file_size": file_size,
                "file_size_mb": round(file_size / 1024 / 1024, 2)
            },
            message=f"Archivo cargado. {len(sheets)} hoja(s) encontrada(s)"
        )
        
    except Exception as e:
        logger.error(f"Error subiendo archivo '{file.filename}': {e}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            message=str(e),
            http_status=500
        )


@router.post(
    "/upload/excel/preview",
    summary="Previsualizar datos de hoja",
    description="Obtiene un preview de los primeros N registros de una hoja específica",
    response_description="Vista previa de los datos con validación de esquema",
    tags=["Excel Upload"]
)
async def preview_excel_sheet(
    file_path: str,
    sheet_name: str,
    rows: int = 100
):
    """
    Obtiene preview de una hoja específica del Excel.
    """
    try:
        # Verificar que el archivo existe
        if not os.path.exists(file_path):
            logger.warning(f"Archivo no encontrado: {file_path}")
            return ResponseFormatter.error(
                code=ResponseCode.NOT_FOUND,
                message="Archivo no encontrado",
                http_status=404
            )
        
        # Obtener preview
        preview_data = await ExcelProcessor.preview_sheet_data(file_path, sheet_name, rows)
        
        logger.info(f"Preview obtenido: '{sheet_name}' ({preview_data['total_rows_preview']} filas)")
        
        return ResponseFormatter.success(
            code=ResponseCode.SUCCESS,
            data=preview_data,
            message=f"Preview de '{sheet_name}' obtenido"
        )
        
    except Exception as e:
        logger.error(f"Error obteniendo preview de '{sheet_name}': {e}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            message=str(e),
            http_status=500
        )


@router.post(
    "/upload/excel/process",
    summary="Procesar y cargar Excel",
    description="Procesa una hoja del Excel y carga masivamente los datos en la BD",
    response_description="Resultado del procesamiento con estadísticas",
    tags=["Excel Upload"]
)
async def process_excel(
    file_path: str,
    sheet_name: str,
    session_id: str,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    """
    Procesa y carga masivamente datos del Excel a la base de datos.
    """
    try:
        # Verificar que el archivo existe
        if not os.path.exists(file_path):
            logger.warning(f"Archivo no encontrado: {file_path}")
            return ResponseFormatter.error(
                code=ResponseCode.NOT_FOUND,
                message="Archivo no encontrado",
                http_status=404
            )
        
        # Procesar e insertar datos
        result = await ExcelProcessor.process_and_insert(
            file_path=file_path,
            sheet_name=sheet_name,
            session_id=session_id,
            db=db
        )
        
        # Programar limpieza del archivo temporal en background
        background_tasks.add_task(
            lambda: os.remove(file_path) if os.path.exists(file_path) else None
        )
        
        logger.info(f"✓ Procesamiento exitoso [{session_id}]: {result['inserted']} registros")
        
        return ResponseFormatter.success(
            code=ResponseCode.SUCCESS,
            data=result,
            message=f"✓ {result['inserted']:,} tareas insertadas exitosamente"
        )
        
    except HTTPException as he:
        # Errores de validación o negocio
        logger.warning(f"Error de validación [{session_id}]: {he.detail}")
        return ResponseFormatter.error(
            code=ResponseCode.VALIDATION_ERROR,
            message=he.detail,
            http_status=he.status_code
        )
        
    except Exception as e:
        # Errores inesperados
        logger.error(f"Error procesando Excel [{session_id}]: {e}")
        return ResponseFormatter.error(
            code=ResponseCode.INTERNAL_ERROR,
            message=str(e),
            http_status=500
        )