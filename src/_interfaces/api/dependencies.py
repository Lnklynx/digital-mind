"""FastAPI 依赖注入 - 仅保留代理单例的依赖函数，以维持路由层兼容性"""

from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from src._infrastructure.database import get_async_session as _get_async_session
from src.knowledge.application.knowledge_service import kb_service


async def get_async_session() -> AsyncIterator[AsyncSession]:
    """FastAPI 异步数据库会话"""
    async for s in _get_async_session():
        yield s


# ========== 重新导出的单例代理 (用于路由层 Depends) ==========

def get_kb_service():
    """获取知识库服务"""
    return kb_service
