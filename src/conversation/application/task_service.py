"""TaskApplicationService: 任务应用服务

职责（任务领域）：
- 任务创建和状态变更
- 任务清理
- 事件发送（仅发送，不处理订阅/持久化）
- 使用TaskDomainService验证业务规则
"""

from __future__ import annotations

import asyncio
import uuid
from typing import Optional

from src._infrastructure.event import EventType, TaskEvent, TaskStatusData, event_bus
from src._shared.utils.logger import get_logger
from src.conversation.domain import (
    Task,
    TaskDomainService,
    TaskExtra,
    TaskStatus,
)
from ..infrastructure.persistence.task_repo import TaskRepositoryImpl

logger = get_logger(__name__)

# ToDo 任务的管理
#   一个会话中是允许同时存在多个任务的，任务的状态有活跃，挂起，取消，完成，失败等状态，
#   但同时只允许存在一个活跃的任务
#   每次和用户交互时，需要一个意图识别层，判断用户的意图是否发生改变，或者确认用户当前意图处理哪一个任务，根据用户意图创建或者激活其中一个任务进行执行
#   上下文的压缩和摘要是基于任务状态的，针对已经完成的任务，可以采用有损的摘要，针对未完成的任务可以使用压缩，压缩要保留关键信息，不能丢失关键内容
#   最近5轮的上下文要使用完整保留，不区分任务

class TaskApplicationService:
    """任务应用服务：专注于任务生命周期管理"""

    def __init__(self):
        self._repository = TaskRepositoryImpl()

    async def create_task(
        self, conversation_id: str, extra: Optional[dict] = None
    ) -> str:
        """创建任务，返回 task_id"""
        task_id = uuid.uuid4().hex

        # 创建Task对象
        task = Task(
            task_id=task_id,
            conversation_id=conversation_id,
            status=TaskStatus.PENDING,
            extra=TaskExtra.from_dict(extra or {}),
        )

        # 持久化
        try:
            await self._repository.save(task)
        except Exception as e:
            logger.error(
                f"任务持久化失败 | task_id: {task_id}, error: {str(e)}", exc_info=True
            )
            raise

        logger.info(f"创建任务 | task_id: {task_id}, conversation_id: {conversation_id}")

        # 异步预热沙箱工作区（后台任务）
        asyncio.create_task(
            self._preheat_sandbox_workspace(conversation_id)
        )

        return task_id

    async def _preheat_sandbox_workspace(self, conversation_id: str) -> None:
        """预热沙箱工作区（后台任务）

        Args:
            conversation_id: 会话ID
        """
        try:
            # 动态导入，避免循环依赖
            from src.sandbox import get_sandbox_manager

            sandbox_service = await get_sandbox_manager()

            # 提前预热工作区
            await sandbox_service.preheat_workspace(conversation_id)

        except Exception as e:
            # 预热失败不应影响任务创建，只记录警告
            logger.warning(
                f"沙箱工作区预热失败 | conversation_id: {conversation_id}, error: {str(e)}"
            )

    async def start_task(self, task_id: str) -> bool:
        """启动任务：验证状态转换 + 更新状态 + 发送事件"""
        # 1. 获取当前任务
        task = await self._repository.find_by_id(task_id)
        if not task:
            logger.warning(f"任务不存在，无法启动 | task_id: {task_id}")
            return False

        # 2. 验证状态转换
        validation = TaskDomainService.validate_transition(
            from_status=task.status,
            to_status=TaskStatus.RUNNING,
        )

        if not validation.allowed:
            logger.warning(
                f"非法状态转换被拒绝 | "
                f"task_id: {task_id}, "
                f"from: {task.status.value}, "
                f"to: {TaskStatus.RUNNING.value}, "
                f"reason: {validation.reason}"
            )
            return False

        # 3. 更新状态
        if not await self._repository.update_status(task_id, TaskStatus.RUNNING):
            return False

        # 4. 记录状态转换
        TaskDomainService.log_transition(task_id, task.status, TaskStatus.RUNNING)

        # 5. 发送事件
        await event_bus.emit(
            TaskEvent(
                task_id=task_id,
                conversation_id=task.conversation_id,
                event_type=EventType.STATUS_TASK_STARTED,
                data=TaskStatusData(message="任务开始执行"),
            )
        )

        logger.info(f"启动任务 | task_id: {task_id}")
        return True

    async def complete_task(self, task_id: str) -> bool:
        """完成任务：验证状态转换 + 更新状态 + 发送事件"""
        # 1. 获取当前任务
        task = await self._repository.find_by_id(task_id)
        if not task:
            logger.warning(f"任务不存在，无法完成 | task_id: {task_id}")
            return False

        # 2. 验证状态转换
        validation = TaskDomainService.validate_transition(
            from_status=task.status,
            to_status=TaskStatus.COMPLETED,
        )

        if not validation.allowed:
            logger.warning(
                f"非法状态转换被拒绝 | "
                f"task_id: {task_id}, "
                f"from: {task.status.value}, "
                f"to: {TaskStatus.COMPLETED.value}, "
                f"reason: {validation.reason}"
            )
            return False

        # 3. 发送完成事件
        await event_bus.emit(
            TaskEvent(
                task_id=task_id,
                conversation_id=task.conversation_id,
                event_type=EventType.STATUS_TASK_COMPLETED,
                data=TaskStatusData(message="任务执行完成"),
            )
        )

        # 4. 更新状态
        await self._repository.update_status(task_id, TaskStatus.COMPLETED)

        # 5. 记录状态转换
        TaskDomainService.log_transition(task_id, task.status, TaskStatus.COMPLETED)

        # 6. 处理副作用（清理资源）
        if validation.side_effects:
            for effect in validation.side_effects:
                logger.info(f"任务完成副作用 | task_id: {task_id}, effect: {effect}")
            # 终态任务需要清理资源
            if TaskDomainService.should_cleanup(TaskStatus.COMPLETED):
                self.cleanup_task(task_id)

        logger.info(f"完成任务 | task_id: {task_id}")
        return True

    async def fail_task(self, task_id: str, error: str) -> bool:
        """任务失败：验证状态转换 + 更新状态 + 发送事件"""
        # 1. 获取当前任务
        task = await self._repository.find_by_id(task_id)
        if not task:
            logger.warning(f"任务不存在，无法标记为失败 | task_id: {task_id}")
            return False

        # 2. 验证状态转换
        validation = TaskDomainService.validate_transition(
            from_status=task.status,
            to_status=TaskStatus.FAILED,
        )

        if not validation.allowed:
            logger.warning(
                f"非法状态转换被拒绝 | "
                f"task_id: {task_id}, "
                f"from: {task.status.value}, "
                f"to: {TaskStatus.FAILED.value}, "
                f"reason: {validation.reason}"
            )
            return False

        # 3. 发送失败事件
        await event_bus.emit(
            TaskEvent(
                task_id=task_id,
                conversation_id=task.conversation_id,
                event_type=EventType.STATUS_TASK_FAILED,
                data=TaskStatusData(message=f"任务执行失败: {error}"),
            )
        )

        # 4. 更新状态
        await self._repository.update_status(task_id, TaskStatus.FAILED, error=error)

        # 5. 记录状态转换
        TaskDomainService.log_transition(task_id, task.status, TaskStatus.FAILED)

        # 6. 处理副作用（清理资源）
        if validation.side_effects:
            for effect in validation.side_effects:
                logger.info(f"任务失败副作用 | task_id: {task_id}, effect: {effect}")
            # 终态任务需要清理资源
            if TaskDomainService.should_cleanup(TaskStatus.FAILED):
                self.cleanup_task(task_id)

        logger.error(f"任务失败 | task_id: {task_id}, error: {error}")
        return True

    async def cancel_task(self, task_id: str, reason: str = "用户取消") -> bool:
        """取消任务：验证状态转换 + 更新状态 + 发送事件

        Args:
            task_id: 任务ID
            reason: 取消原因

        Returns:
            是否成功取消
        """
        # 1. 获取当前任务
        task = await self._repository.find_by_id(task_id)
        if not task:
            logger.warning(f"任务不存在，无法取消 | task_id: {task_id}")
            return False

        # 2. 验证状态转换
        validation = TaskDomainService.validate_transition(
            from_status=task.status,
            to_status=TaskStatus.CANCELLED,
        )

        if not validation.allowed:
            logger.warning(
                f"非法状态转换被拒绝 | "
                f"task_id: {task_id}, "
                f"from: {task.status.value}, "
                f"to: {TaskStatus.CANCELLED.value}, "
                f"reason: {validation.reason}"
            )
            return False

        # 3. 发送取消事件
        await event_bus.emit(
            TaskEvent(
                task_id=task_id,
                conversation_id=task.conversation_id,
                event_type=EventType.STATUS_TASK_CANCELLED,
                data=TaskStatusData(message=f"任务已取消: {reason}"),
            )
        )

        # 4. 更新状态
        await self._repository.update_status(task_id, TaskStatus.CANCELLED, error=reason)

        # 5. 记录状态转换
        TaskDomainService.log_transition(task_id, task.status, TaskStatus.CANCELLED)

        # 6. 处理副作用（清理资源）
        if validation.side_effects:
            for effect in validation.side_effects:
                logger.info(f"任务取消副作用 | task_id: {task_id}, effect: {effect}")
            # 终态任务需要清理资源
            if TaskDomainService.should_cleanup(TaskStatus.CANCELLED):
                self.cleanup_task(task_id)

        logger.info(f"取消任务 | task_id: {task_id}, reason: {reason}")
        return True

    async def get_task(self, task_id: str) -> Optional[Task]:
        """获取任务信息"""
        return await self._repository.find_by_id(task_id)

    async def resume_task(self, task_id: str) -> bool:
        """恢复任务执行：验证状态转换 + 更新状态"""
        # 1. 获取当前任务
        task = await self._repository.find_by_id(task_id)
        if not task:
            logger.warning(f"任务不存在，无法恢复 | task_id: {task_id}")
            return False

        # 2. 验证状态转换
        validation = TaskDomainService.validate_transition(
            from_status=task.status,
            to_status=TaskStatus.RUNNING,
        )

        if not validation.allowed:
            logger.warning(
                f"非法状态转换被拒绝 | "
                f"task_id: {task_id}, "
                f"from: {task.status.value}, "
                f"to: {TaskStatus.RUNNING.value}, "
                f"reason: {validation.reason}"
            )
            return False

        # 3. 更新状态
        if not await self._repository.update_status(task_id, TaskStatus.RUNNING):
            return False

        # 4. 记录状态转换
        TaskDomainService.log_transition(task_id, task.status, TaskStatus.RUNNING)

        logger.info(f"恢复任务执行 | task_id: {task_id}")
        return True

    async def update_status(self, task_id: str, status: TaskStatus) -> bool:
        """更新任务状态（通用方法）"""
        if status == TaskStatus.RUNNING:
            return await self.start_task(task_id)
        elif status == TaskStatus.COMPLETED:
            return await self.complete_task(task_id)
        elif status == TaskStatus.FAILED:
            return await self.fail_task(task_id, "任务执行失败")
        elif status == TaskStatus.WAITING_USER:
            # 对于 WAITING_USER，直接更新状态
            await self._repository.update_status(task_id, TaskStatus.WAITING_USER)
            return True
        else:
            # 其他状态直接更新
            await self._repository.update_status(task_id, status)
            return True

    async def get_waiting_task(self, conversation_id: str) -> Optional[Task]:
        """获取会话中等待用户输入的任务"""
        return await self._repository.find_waiting_task(conversation_id)

    async def get_paused_state(self, task_id: str) -> Optional[dict]:
        """获取暂停的任务状态"""
        return await self._repository.get_paused_state(task_id)

    async def update_task_extra(self, task_id: str, extra_data: dict) -> None:
        """更新任务的 extra 字段

        Args:
            task_id: 任务ID
            extra_data: 要更新的 extra 数据（会合并到现有 extra 中）

        Raises:
            ValueError: 任务不存在时抛出
        """
        task = await self._repository.find_by_id(task_id)
        if not task:
            raise ValueError(f"任务不存在: {task_id}")

        # 合并 extra 数据
        current_extra = task.extra.to_dict() if task.extra else {}
        current_extra.update(extra_data)

        # 更新任务
        await self._repository.update_extra(task_id, current_extra)
        logger.info(f"更新任务 extra | task_id: {task_id}, keys: {list(extra_data.keys())}")

    def cleanup_task(self, task_id: str) -> None:
        """清理任务资源"""
        event_bus.remove_queue(task_id)
        logger.info(f"清理任务 | task_id: {task_id}")


# 全局唯一实例
task_application_service = TaskApplicationService()
