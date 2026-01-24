"""TaskRepository 接口

定义任务数据访问的抽象接口（Repository模式）。
"""
from abc import ABC, abstractmethod
from typing import Optional

from .task import Task
from .task_domain_service import TaskStatus


class TaskRepository(ABC):
    """任务仓储接口

    职责：定义任务持久化的契约
    特点：
    - 面向领域对象（Task）而非数据模型
    - 隔离领域层与基础设施层
    - 便于测试（可Mock）

    实现要求：
    - 实现类应在 _infrastructure 层
    - 实现类负责 Task <-> DB Model 的转换
    - 实现类处理具体的存储技术细节
    """

    @abstractmethod
    async def save(self, task: Task) -> Task:
        """保存任务（创建或更新）

        Args:
            task: Task对象

        Returns:
            保存后的Task对象
        """
        pass

    @abstractmethod
    async def find_by_id(self, task_id: str) -> Optional[Task]:
        """根据任务ID查找任务

        Args:
            task_id: 任务ID

        Returns:
            Task对象或None
        """
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass

    @abstractmethod
    async def delete(self, task_id: str) -> bool:
        """删除任务

        Args:
            task_id: 任务ID

        Returns:
            是否删除成功
        """
        pass

    @abstractmethod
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
        pass
