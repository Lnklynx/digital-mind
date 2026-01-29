"""工作区元数据仓储

管理工作区元数据的持久化操作。
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.persistence.models import SandboxWorkspace

logger = get_logger(__name__)


class WorkspaceMetadataRepository:
    """工作区元数据仓储

    职责：
    - 创建和查询工作区元数据
    - 更新工作区统计信息
    - 管理工作区清理标记
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
            self,
            conversation_id: str,
            base_path: str,
    ) -> SandboxWorkspace:
        """创建工作区元数据记录"""
        workspace = SandboxWorkspace(
            conversation_id=conversation_id,
            base_path=base_path,
            size_bytes=0,
            file_count=0,
            last_accessed_at=datetime.now(),
            should_cleanup=False,
        )

        self.session.add(workspace)
        await self.session.flush()
        await self.session.refresh(workspace)

        logger.info(f"工作区元数据创建成功: {conversation_id}")
        return workspace

    async def get_by_conversation_id(
            self, conversation_id: str
    ) -> Optional[SandboxWorkspace]:
        """根据会话ID获取工作区元数据"""
        stmt = select(SandboxWorkspace).where(
            SandboxWorkspace.conversation_id == conversation_id,
            SandboxWorkspace.is_deleted == False,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_stats(
            self,
            conversation_id: str,
            size_bytes: int,
            file_count: int,
    ) -> None:
        """更新工作区统计信息"""
        stmt = (
            update(SandboxWorkspace)
            .where(SandboxWorkspace.conversation_id == conversation_id)
            .values(
                size_bytes=size_bytes,
                file_count=file_count,
                last_accessed_at=datetime.now(),
                updated_at=datetime.now(),
            )
        )
        await self.session.execute(stmt)

    async def mark_for_cleanup(self, conversation_id: str) -> None:
        """标记工作区需要清理"""
        stmt = (
            update(SandboxWorkspace)
            .where(SandboxWorkspace.conversation_id == conversation_id)
            .values(should_cleanup=True, updated_at=datetime.now())
        )
        await self.session.execute(stmt)
        logger.info(f"工作区已标记为待清理: {conversation_id}")

    async def list_for_cleanup(self) -> List[SandboxWorkspace]:
        """列出所有需要清理的工作区"""
        stmt = select(SandboxWorkspace).where(
            SandboxWorkspace.should_cleanup == True,  # noqa: E712
            SandboxWorkspace.is_deleted == False,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete(self, conversation_id: str) -> None:
        """逻辑删除工作区元数据"""
        stmt = (
            update(SandboxWorkspace)
            .where(SandboxWorkspace.conversation_id == conversation_id)
            .values(is_deleted=True, updated_at=datetime.now())
        )
        await self.session.execute(stmt)
        logger.info(f"工作区元数据已删除: {conversation_id}")
