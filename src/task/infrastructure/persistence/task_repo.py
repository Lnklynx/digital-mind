"""TaskRepository 实现

实现 TaskRepository 接口，提供数据库访问功能。
"""
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlmodel import select

from src._infrastructure.persistence.models import Task as TaskModel
from src._infrastructure.persistence.session import async_session
from src.task.domain import (
    Task,
    TaskRepository,
    TaskStatus,
    TaskExtra,
)
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class TaskRepositoryImpl(TaskRepository):
    """Task仓储实现 - SQLModel/PostgreSQL

    职责：
    - 实现 TaskRepository 接口
    - Task <-> TaskModel 转换
    - 数据库访问逻辑
    """

    async def save(self, task: Task) -> Task:
        """保存任务（创建或更新）

        Args:
            task: Task对象

        Returns:
            保存后的Task对象
        """
        async with async_session() as db:
            # 查找是否已存在
            result = await db.execute(
                select(TaskModel).where(
                    TaskModel.task_id == task.task_id,
                    TaskModel.is_deleted == False  # noqa: E712
                )
            )
            existing = result.scalar_one_or_none()

            if existing:
                # 更新现有任务
                existing.conversation_uid = task.conversation_uid
                existing.status = task.status.value
                existing.extra = task.extra.to_dict()
                existing.started_at = task.started_at
                existing.completed_at = task.completed_at
                existing.updated_at = datetime.now()

                # 如果有错误信息，保存到error字段
                if task.extra.error_message:
                    existing.error = task.extra.error_message

                # 计算duration_ms
                if existing.started_at and existing.completed_at:
                    duration = existing.completed_at - existing.started_at
                    existing.duration_ms = int(duration.total_seconds() * 1000)

                db.add(existing)
                await db.commit()
                await db.refresh(existing)

                logger.debug(f"任务已更新 | task_id: {task.task_id}")
                return self._model_to_task(existing)
            else:
                # 创建新任务
                task_model = TaskModel(
                    task_id=task.task_id,
                    conversation_uid=task.conversation_uid,
                    status=task.status.value,
                    extra=task.extra.to_dict(),
                    started_at=task.started_at,
                    completed_at=task.completed_at,
                )

                if task.extra.error_message:
                    task_model.error = task.extra.error_message

                db.add(task_model)
                await db.commit()
                await db.refresh(task_model)

                logger.info(f"任务已创建 | task_id: {task.task_id}")
                return self._model_to_task(task_model)

    async def find_by_id(self, task_id: str) -> Optional[Task]:
        """根据任务ID查找任务

        Args:
            task_id: 任务ID

        Returns:
            Task对象或None
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel).where(
                    TaskModel.task_id == task_id,
                    TaskModel.is_deleted == False  # noqa: E712
                )
            )
            task_model = result.scalar_one_or_none()

            if not task_model:
                return None

            return self._model_to_task(task_model)

    async def find_by_conversation(
        self,
        conversation_uid: str,
        limit: int = 100,
    ) -> list[Task]:
        """查找会话的所有任务

        Args:
            conversation_uid: 会话UID
            limit: 返回数量限制

        Returns:
            Task对象列表（按创建时间倒序）
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel)
                .where(
                    TaskModel.conversation_uid == conversation_uid,
                    TaskModel.is_deleted == False  # noqa: E712
                )
                .order_by(TaskModel.created_at.desc())
                .limit(limit)
            )
            task_models = result.scalars().all()

            tasks = [self._model_to_task(tm) for tm in task_models]

            logger.debug(
                f"查询会话任务 | conversation_uid: {conversation_uid}, "
                f"found: {len(tasks)}"
            )

            return tasks

    async def find_by_status(
        self,
        status: TaskStatus,
        limit: int = 100,
    ) -> list[Task]:
        """根据状态查找任务

        Args:
            status: 任务状态
            limit: 返回数量限制

        Returns:
            Task对象列表
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel)
                .where(
                    TaskModel.status == status.value,
                    TaskModel.is_deleted == False  # noqa: E712
                )
                .order_by(TaskModel.created_at.desc())
                .limit(limit)
            )
            task_models = result.scalars().all()

            tasks = [self._model_to_task(tm) for tm in task_models]

            logger.debug(
                f"按状态查询任务 | status: {status.value}, found: {len(tasks)}"
            )

            return tasks

    async def find_waiting_task(
        self,
        conversation_uid: str,
    ) -> Optional[Task]:
        """查找会话中等待用户输入的任务

        Args:
            conversation_uid: 会话UID

        Returns:
            Task对象或None
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel)
                .where(
                    TaskModel.conversation_uid == conversation_uid,
                    TaskModel.status == TaskStatus.WAITING_USER.value,
                    TaskModel.is_deleted == False  # noqa: E712
                )
                .order_by(TaskModel.created_at.desc())
            )
            task_model = result.scalar_one_or_none()

            if not task_model:
                return None

            logger.debug(
                f"找到等待用户输入的任务 | "
                f"conversation_uid: {conversation_uid}, "
                f"task_id: {task_model.task_id}"
            )

            return self._model_to_task(task_model)

    async def update_status(
        self,
        task_id: str,
        status: TaskStatus,
        error: Optional[str] = None,
    ) -> bool:
        """更新任务状态

        Args:
            task_id: 任务ID
            status: 新状态
            error: 错误信息（仅在失败时）

        Returns:
            是否更新成功
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel).where(
                    TaskModel.task_id == task_id,
                    TaskModel.is_deleted == False  # noqa: E712
                )
            )
            task_model = result.scalar_one_or_none()

            if not task_model:
                logger.warning(f"任务不存在，无法更新状态 | task_id: {task_id}")
                return False

            # 更新状态
            old_status = task_model.status
            task_model.status = status.value
            task_model.updated_at = datetime.now()

            # 记录时间戳
            if status == TaskStatus.RUNNING and not task_model.started_at:
                task_model.started_at = datetime.now()

            if status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
                if not task_model.completed_at:
                    task_model.completed_at = datetime.now()

                # 计算耗时
                if task_model.started_at:
                    duration = task_model.completed_at - task_model.started_at
                    task_model.duration_ms = int(duration.total_seconds() * 1000)

            # 保存错误信息
            if error:
                task_model.error = error
                # 同时保存到extra中
                if not task_model.extra:
                    task_model.extra = {}
                task_model.extra["error_message"] = error

            db.add(task_model)
            await db.commit()

            logger.info(
                f"任务状态已更新 | task_id: {task_id}, "
                f"{old_status} -> {status.value}"
            )

            return True

    async def save_paused_state(
        self,
        task_id: str,
        state: dict,
    ) -> bool:
        """保存暂停的任务状态

        Args:
            task_id: 任务ID
            state: 状态数据（JSON）

        Returns:
            是否保存成功
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel).where(
                    TaskModel.task_id == task_id,
                    TaskModel.is_deleted == False  # noqa: E712
                )
            )
            task_model = result.scalar_one_or_none()

            if not task_model:
                logger.warning(f"任务不存在，无法保存状态 | task_id: {task_id}")
                return False

            if not task_model.extra:
                task_model.extra = {}
            task_model.extra["paused_state"] = state
            task_model.updated_at = datetime.now()

            db.add(task_model)
            await db.commit()

            logger.debug(f"保存暂停状态 | task_id: {task_id}")
            return True

    async def get_paused_state(
        self,
        task_id: str,
    ) -> Optional[dict]:
        """获取暂停的任务状态

        Args:
            task_id: 任务ID

        Returns:
            状态数据或None
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel).where(
                    TaskModel.task_id == task_id,
                    TaskModel.is_deleted == False  # noqa: E712
                )
            )
            task_model = result.scalar_one_or_none()

            if not task_model or not task_model.extra:
                return None

            return task_model.extra.get("paused_state")

    async def delete(self, task_id: str) -> bool:
        """删除任务（软删除）

        Args:
            task_id: 任务ID

        Returns:
            是否删除成功
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel).where(
                    TaskModel.task_id == task_id,
                    TaskModel.is_deleted == False  # noqa: E712
                )
            )
            task_model = result.scalar_one_or_none()

            if not task_model:
                logger.warning(f"任务不存在，无法删除 | task_id: {task_id}")
                return False

            task_model.is_deleted = True
            task_model.updated_at = datetime.now()

            db.add(task_model)
            await db.commit()

            logger.info(f"任务已删除 | task_id: {task_id}")
            return True

    async def count_by_conversation(
        self,
        conversation_uid: str,
    ) -> int:
        """统计会话的任务数量

        Args:
            conversation_uid: 会话UID

        Returns:
            任务数量
        """
        async with async_session() as db:
            result = await db.execute(
                select(TaskModel).where(
                    TaskModel.conversation_uid == conversation_uid,
                    TaskModel.is_deleted == False  # noqa: E712
                )
            )
            task_models = result.scalars().all()

            return len(task_models)

    # 辅助方法

    def _model_to_task(self, task_model: TaskModel) -> Task:
        """将数据库模型转换为Task对象

        Args:
            task_model: 数据库模型

        Returns:
            Task对象
        """
        # 解析extra字段
        extra_data = task_model.extra or {}

        # 如果error字段存在且extra中没有error_message，则添加
        if task_model.error and "error_message" not in extra_data:
            extra_data["error_message"] = task_model.error

        # 创建TaskExtra
        extra = TaskExtra.from_dict(extra_data)

        # 创建Task对象
        return Task(
            task_id=task_model.task_id,
            conversation_uid=task_model.conversation_uid,
            status=TaskStatus(task_model.status),
            extra=extra,
            created_at=task_model.created_at,
            updated_at=task_model.updated_at,
            started_at=task_model.started_at,
            completed_at=task_model.completed_at,
            paused_state=extra_data.get("paused_state"),
        )
