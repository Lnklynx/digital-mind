"""Embedder 注册表 - 按 model 缓存实例，避免重复加载"""
from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from .infrastructure.embedder_impl import TextEmbedder

logger = get_logger(__name__)


class EmbedderRegistry:
    """Embedder 实例缓存池"""

    _instances: dict[str, "TextEmbedder"] = {}
    _lock = threading.Lock()

    @classmethod
    def get(cls, model_name: str, model_dir: str | None = None) -> "TextEmbedder":
        """获取 embedder 实例（缓存）"""
        from .infrastructure.embedder_impl import TextEmbedder

        cache_key = f"{model_name}:{model_dir or ''}"

        if cache_key not in cls._instances:
            with cls._lock:
                if cache_key not in cls._instances:
                    logger.info(f"[EmbedderRegistry] 创建 embedder: {model_name}")
                    cls._instances[cache_key] = TextEmbedder(model_name, model_dir)

        return cls._instances[cache_key]

    @classmethod
    def clear(cls):
        """清空缓存（测试用）"""
        with cls._lock:
            cls._instances.clear()
