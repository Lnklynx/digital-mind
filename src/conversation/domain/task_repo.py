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
    """

    @abstractmethod
    async def save(self, task: Task) -> Task:
        """保存任务（创建或更新）"""
        pass

    @abstractmethod
    async def find_by_id(self, task_id: str) -> Optional[Task]:
        """根据任务ID查找任务"""
        pass

    @abstractmethod
    async def find_by_conversation(
        self,
        conversation_uid: str,
        limit: int = 100,
    ) -> list[Task]:
        """查找会话的所有任务"""
        pass

    @abstractmethod
    async def find_by_status(
        self,
        status: TaskStatus,
        limit: int = 100,
    ) -> list[Task]:
        """根据状态查找任务"""
        pass

    @abstractmethod
    async def find_waiting_task(
        self,
        conversation_uid: str,
    ) -> Optional[Task]:
        """查找会话中等待用户输入的任务"""
        pass

    @abstractmethod
    async def update_status(
        self,
        task_id: str,
        status: TaskStatus,
        error: Optional[str] = None,
    ) -> bool:
        """更新任务状态"""
        pass

    @abstractmethod
    async def save_paused_state(
        self,
        task_id: str,
        state: dict,
    ) -> bool:
        """保存暂停的任务状态"""
        pass

    @abstractmethod
    async def get_paused_state(
        self,
        task_id: str,
    ) -> Optional[dict]:
        """获取暂停的任务状态"""
        pass

    @abstractmethod
    async def delete(self, task_id: str) -> bool:
        """删除任务"""
        pass

    @abstractmethod
    async def count_by_conversation(
        self,
        conversation_uid: str,
    ) -> int:
        """统计会话的任务数量"""
        pass
