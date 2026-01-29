"""容器使用记录仓储实现

管理容器使用记录的持久化操作。
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.persistence.models import SandboxContainerUsage

logger = get_logger(__name__)


class ContainerUsageRepository:
    """容器使用记录仓储

    职责：
    - 记录容器执行历史
    - 查询容器使用统计
    - 支持审计和分析
    """

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        container_id: str,
        conversation_id: str,
        command: Optional[str] = None,
        started_at: Optional[datetime] = None,
    ) -> SandboxContainerUsage:
        """创建容器使用记录

        Args:
            container_id: 容器ID
            conversation_id: 会话ID
            command: 执行的命令
            started_at: 开始时间

        Returns:
            SandboxContainerUsage: 创建的使用记录
        """
        usage = SandboxContainerUsage(
            container_id=container_id,
            conversation_id=conversation_id,
            command=command,
            started_at=started_at or datetime.now(),
        )

        self.session.add(usage)
        await self.session.flush()
        await self.session.refresh(usage)

        return usage

    async def complete(
        self,
        usage_id: int,
        success: bool,
        execution_time_ms: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        """完成容器使用记录

        Args:
            usage_id: 使用记录ID
            success: 是否成功
            execution_time_ms: 执行耗时（毫秒）
            error_message: 错误信息
        """
        usage = await self.session.get(SandboxContainerUsage, usage_id)
        if usage:
            usage.success = success
            usage.execution_time_ms = execution_time_ms
            usage.error_message = error_message
            usage.completed_at = datetime.now()
            usage.updated_at = datetime.now()
            await self.session.flush()

    async def get_by_conversation(
        self, conversation_id: str, limit: int = 100
    ) -> List[SandboxContainerUsage]:
        """获取会话的容器使用记录

        Args:
            conversation_id: 会话ID
            limit: 返回记录数量限制

        Returns:
            List[SandboxContainerUsage]: 使用记录列表
        """
        stmt = (
            select(SandboxContainerUsage)
            .where(
                SandboxContainerUsage.conversation_id == conversation_id,
                SandboxContainerUsage.is_deleted == False,  # noqa: E712
            )
            .order_by(SandboxContainerUsage.started_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_container(
        self, container_id: str, limit: int = 100
    ) -> List[SandboxContainerUsage]:
        """获取容器的使用记录

        Args:
            container_id: 容器ID
            limit: 返回记录数量限制

        Returns:
            List[SandboxContainerUsage]: 使用记录列表
        """
        stmt = (
            select(SandboxContainerUsage)
            .where(
                SandboxContainerUsage.container_id == container_id,
                SandboxContainerUsage.is_deleted == False,  # noqa: E712
            )
            .order_by(SandboxContainerUsage.started_at.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
