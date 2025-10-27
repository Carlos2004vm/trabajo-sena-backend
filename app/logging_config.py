"""
Configuración centralizada del sistema de logging
"""
import logging
import sys
from pathlib import Path


def setup_logging(log_level=logging.INFO):
    """
    Configura el sistema de logging para toda la aplicación
    
    Args:
        log_level: Nivel de logging (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    log_dir = Path('logs')
    log_dir.mkdir(exist_ok=True)
    
    log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    date_format = '%Y-%m-%d %H:%M:%S'
    
    logging.basicConfig(
        level=log_level,
        format=log_format,
        datefmt=date_format,
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler('logs/app.log', encoding='utf-8'),
            logging.FileHandler('logs/errors.log', level=logging.ERROR, encoding='utf-8')
        ]
    )
    
    logging.getLogger('sqlalchemy.engine').setLevel(logging.WARNING)
    logging.getLogger('uvicorn').setLevel(logging.INFO)
    
    logger = logging.getLogger(__name__)
    logger.info("Sistema de logging configurado correctamente")