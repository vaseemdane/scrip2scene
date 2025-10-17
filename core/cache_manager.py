"""
core/cache_manager.py
=====================
Scalable cache manager supporting file-based and Redis caching
"""

import hashlib
import json
import time
from pathlib import Path
from typing import Optional, Any
import logging

logger = logging.getLogger(__name__)

class CacheManager:
    """
    Flexible cache manager with file-based and Redis support
    Automatically uses Redis if available, falls back to file-based
    """
    
    def __init__(self, cache_dir: Path, ttl: int = 86400, use_redis: bool = True):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.ttl = ttl
        self.redis_client = None
        
        # Try to initialize Redis
        if use_redis:
            try:
                import redis
                self.redis_client = redis.Redis(
                    host='localhost',
                    port=6379,
                    db=0,
                    decode_responses=True,
                    socket_connect_timeout=2
                )
                # Test connection
                self.redis_client.ping()
                logger.info("Redis cache initialized")
            except Exception as e:
                logger.warning(f"Redis not available, using file cache: {e}")
                self.redis_client = None
    
    def _get_cache_key(self, concept: str, model: str) -> str:
        """Generate cache key"""
        return hashlib.md5(f"{concept}:{model}".encode()).hexdigest()
    
    def get(self, concept: str, model: str) -> Optional[str]:
        """Get cached script"""
        cache_key = self._get_cache_key(concept, model)
        
        try:
            if self.redis_client:
                return self._redis_get(cache_key)
            else:
                return self._file_get(cache_key)
        except Exception as e:
            logger.error(f"Cache get error: {e}")
            return None
    
    def set(self, concept: str, model: str, script: str) -> bool:
        """Cache script"""
        cache_key = self._get_cache_key(concept, model)
        
        try:
            if self.redis_client:
                return self._redis_set(cache_key, script, concept)
            else:
                return self._file_set(cache_key, script, concept)
        except Exception as e:
            logger.error(f"Cache set error: {e}")
            return False
    
    def _redis_get(self, cache_key: str) -> Optional[str]:
        """Get from Redis"""
        data = self.redis_client.get(f"manim:{cache_key}")
        if data:
            cache_data = json.loads(data)
            if time.time() - cache_data['timestamp'] < self.ttl:
                logger.info(f"Redis cache hit: {cache_key}")
                return cache_data['script']
        return None
    
    def _redis_set(self, cache_key: str, script: str, concept: str) -> bool:
        """Set in Redis"""
        data = {
            'script': script,
            'timestamp': time.time(),
            'concept': concept[:100]
        }
        self.redis_client.setex(
            f"manim:{cache_key}",
            self.ttl,
            json.dumps(data)
        )
        logger.info(f"Cached to Redis: {cache_key}")
        return True
    
    def _file_get(self, cache_key: str) -> Optional[str]:
        """Get from file"""
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        if cache_file.exists():
            try:
                with open(cache_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if time.time() - data['timestamp'] < self.ttl:
                        logger.info(f"File cache hit: {cache_key}")
                        return data['script']
            except Exception as e:
                logger.error(f"File cache read error: {e}")
        return None
    
    def _file_set(self, cache_key: str, script: str, concept: str) -> bool:
        """Set in file"""
        cache_file = self.cache_dir / f"{cache_key}.json"
        
        data = {
            'script': script,
            'timestamp': time.time(),
            'concept': concept[:100]
        }
        
        try:
            with open(cache_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False)
            logger.info(f"Cached to file: {cache_key}")
            return True
        except Exception as e:
            logger.error(f"File cache write error: {e}")
            return False
    
    def clear_all(self):
        """Clear all cache"""
        try:
            if self.redis_client:
                # Clear Redis
                for key in self.redis_client.scan_iter("manim:*"):
                    self.redis_client.delete(key)
                logger.info("Redis cache cleared")
            
            # Clear file cache
            for cache_file in self.cache_dir.glob("*.json"):
                cache_file.unlink()
            logger.info("File cache cleared")
            
        except Exception as e:
            logger.error(f"Cache clear error: {e}")
    
    def get_stats(self) -> dict:
        """Get cache statistics"""
        stats = {
            'type': 'redis' if self.redis_client else 'file',
            'ttl': self.ttl
        }
        
        try:
            if self.redis_client:
                stats['keys'] = len(list(self.redis_client.scan_iter("manim:*")))
            else:
                stats['keys'] = len(list(self.cache_dir.glob("*.json")))
        except:
            stats['keys'] = 0
        
        return stats