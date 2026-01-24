"""Knowledge模块 API 接口层"""

from .router import router as knowledge_router
from .document_router import router as document_router
from .vector_store_router import router as vector_store_router

__all__ = ["knowledge_router", "document_router", "vector_store_router"]
