"""Embedding 模块 - 向量化基础设施"""

# 仅保留注册表，具体实现类由使用方从具体子模块导入，以避免循环引用
from .registry import EmbedderRegistry

__all__ = ["EmbedderRegistry"]
