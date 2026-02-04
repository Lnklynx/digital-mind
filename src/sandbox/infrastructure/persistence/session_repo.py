"""会话仓储

管理沙箱会话记录的持久化操作。
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.persistence.models import SandboxSessionModel

logger = get_logger(__name__)


class SessionRepository:
    """会话仓储

    职责：
    - 创建和查询沙箱会话记录
    - 更新会话状态和使用统计
    - 管理会话生命周期
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
            self,
            conversation_id: str,
            user_id: Optional[str],
            workspace_path: str,
            status: str = "idle",
    ) -> SandboxSessionModel:
        """创建沙箱会话记录"""
        sandbox_session = SandboxSessionModel(
            conversation_id=conversation_id,
            user_id=user_id,
            workspace_path=workspace_path,
            status=status,
            execution_count=0,
            last_used_at=datetime.now(),
        )

        self.session.add(sandbox_session)
        await self.session.flush()
        await self.session.refresh(sandbox_session)

        logger.info(f"沙箱会话创建成功: {conversation_id}")
        return sandbox_session

    async def get_by_conversation_id(
            self, conversation_id: str
    ) -> Optional[SandboxSessionModel]:
        """根据会话ID获取沙箱会话"""
        stmt = select(SandboxSessionModel).where(
            SandboxSessionModel.conversation_id == conversation_id,
            SandboxSessionModel.is_deleted == False,  # noqa: E712
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def update_status(
            self, conversation_id: str, status: str
    ) -> None:
        """更新会话状态"""
        stmt = (
            update(SandboxSessionModel)
            .where(SandboxSessionModel.conversation_id == conversation_id)
            .values(status=status, updated_at=datetime.now())
        )
        await self.session.execute(stmt)
        logger.debug(f"沙箱会话状态更新: {conversation_id} -> {status}")

    async def increment_execution_count(
            self, conversation_id: str
    ) -> None:
        """增加执行次数"""
        stmt = (
            update(SandboxSessionModel)
            .where(SandboxSessionModel.conversation_id == conversation_id)
            .values(
                execution_count=SandboxSessionModel.execution_count + 1,
                last_used_at=datetime.now(),
                updated_at=datetime.now(),
            )
        )
        await self.session.execute(stmt)

    async def terminate(self, conversation_id: str) -> None:
        """终止会话"""
        stmt = (
            update(SandboxSessionModel)
            .where(SandboxSessionModel.conversation_id == conversation_id)
            .values(
                status="terminated",
                terminated_at=datetime.now(),
                updated_at=datetime.now(),
            )
        )
        await self.session.execute(stmt)
        logger.info(f"沙箱会话已终止: {conversation_id}")

    async def delete(self, conversation_id: str) -> None:
        """逻辑删除会话"""
        stmt = (
            update(SandboxSessionModel)
            .where(SandboxSessionModel.conversation_id == conversation_id)
            .values(is_deleted=True, updated_at=datetime.now())
        )
        await self.session.execute(stmt)
        logger.info(f"沙箱会话已删除: {conversation_id}")

    async def update_workspace_restored(
            self,
            conversation_id: str,
            restored: bool = True,
            sync_version: Optional[int] = None,
    ) -> None:
        """更新工作区恢复状态

        Args:
            conversation_id: 会话ID
            restored: 是否已恢复
            sync_version: 同步版本号（可选）
        """
        values = {
            "workspace_restored": restored,
            "last_sync_at": datetime.now(),
            "updated_at": datetime.now(),
        }
        if sync_version is not None:
            values["sync_version"] = sync_version

        stmt = (
            update(SandboxSessionModel)
            .where(SandboxSessionModel.conversation_id == conversation_id)
            .values(**values)
        )
        await self.session.execute(stmt)
        logger.debug(f"工作区恢复状态已更新: {conversation_id} -> {restored}")
