"""
utils/cleanup.py
================
File cleanup utilities
"""

import os
import time
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

def cleanup_old_files(directory: Path, max_age_hours: int = 24, extensions: list = None):
    """
    Remove old files from directory
    
    Args:
        directory: Directory to clean
        max_age_hours: Maximum file age in hours
        extensions: List of extensions to clean (e.g., ['.mp4', '.json'])
    """
    if extensions is None:
        extensions = ['.mp4', '.json', '.py']
    
    try:
        directory = Path(directory)
        if not directory.exists():
            return
        
        current_time = time.time()
        max_age_seconds = max_age_hours * 3600
        
        removed_count = 0
        removed_size = 0
        
        for file_path in directory.rglob('*'):
            if file_path.is_file():
                # Check extension
                if file_path.suffix in extensions:
                    # Check age
                    file_age = current_time - file_path.stat().st_mtime
                    if file_age > max_age_seconds:
                        file_size = file_path.stat().st_size
                        file_path.unlink()
                        removed_count += 1
                        removed_size += file_size
        
        if removed_count > 0:
            logger.info(
                f"Cleaned up {removed_count} files "
                f"({removed_size / 1024 / 1024:.2f} MB) from {directory}"
            )
    
    except Exception as e:
        logger.error(f"Cleanup failed: {e}")
