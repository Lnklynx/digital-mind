"""Memory Repository接口

Repository接口定义在领域层，实现在基础设施层。
这遵循依赖倒置原则（DIP）。
"""
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .memory import Memory


class MemoryRepository(ABC):
    """记忆仓储接口

    职责: 定义记忆的持久化接口，隔离领域层与数据访问细节。

    注意: 接口定义在领域层，实现在基础设施层（_infrastructure/）
    """

    @abstractmethod
    async def save(self, memory: "Memory") -> "Memory":
        """保存记忆

        Args:
            memory: 记忆聚合根

        Returns:
            保存后的记忆（包含生成的ID）
        """
        pass

    @abstractmethod
    async def save_batch(self, memories: list["Memory"]) -> list["Memory"]:
        """批量保存记忆

        Args:
            memories: 记忆列表

        Returns:
            保存后的记忆列表
        """
        pass

    @abstractmethod
    async def find_by_id(self, memory_id: str) -> "Memory | None":
        """根据内部ID查找记忆

        Args:
            memory_id: 内部ID

        Returns:
            记忆聚合根，如果不存在则返回None
        """
        pass

    @abstractmethod
    async def find_by_uid(self, memory_uid: str) -> "Memory | None":
        """根据业务UID查找记忆

        Args:
            memory_uid: 业务唯一标识

        Returns:
            记忆聚合根，如果不存在则返回None
        """
        pass

    @abstractmethod
    async def find_by_user(
        self,
        user_id: int,
        limit: int = 100,
        offset: int = 0,
        include_superseded: bool = False,
    ) -> list["Memory"]:
        """查找用户的所有记忆

        Args:
            user_id: 用户ID
            limit: 返回数量限制
            offset: 偏移量
            include_superseded: 是否包含已被替代的记忆

        Returns:
            记忆列表
        """
        pass

    @abstractmethod
    async def find_similar(
        self,
        content: str,
        user_id: int,
        limit: int = 10,
        similarity_threshold: float = 0.7,
    ) -> list["Memory"]:
        """查找相似记忆（基于向量相似度）

        Args:
            content: 内容文本
            user_id: 用户ID
            limit: 返回数量限制
            similarity_threshold: 相似度阈值

        Returns:
            相似记忆列表（按相似度降序）
        """
        pass

    @abstractmethod
    async def search(
        self,
        user_id: int,
        query: str,
        top_k: int = 5,
        memory_types: list[str] | None = None,
        min_confidence: float | None = None,
        min_importance: float | None = None,
    ) -> list["Memory"]:
        """搜索记忆

        Args:
            user_id: 用户ID
            query: 查询文本
            top_k: 返回数量
            memory_types: 记忆类型过滤（可选）
            min_confidence: 最小置信度过滤（可选）
            min_importance: 最小重要性过滤（可选）

        Returns:
            搜索结果列表（按相关性降序）
        """
        pass

    @abstractmethod
    async def delete(self, memory_uid: str) -> bool:
        """删除记忆

        Args:
            memory_uid: 记忆UID

        Returns:
            是否删除成功
        """
        pass

    @abstractmethod
    async def delete_superseded(
        self, user_id: int, older_than_days: int = 90
    ) -> int:
        """删除已被替代的旧记忆

        Args:
            user_id: 用户ID
            older_than_days: 超过多少天的旧记忆

        Returns:
            删除的记忆数量
        """
        pass

    @abstractmethod
    async def update_access(self, memory_uid: str) -> bool:
        """更新访问时间和访问计数

        Args:
            memory_uid: 记忆UID

        Returns:
            是否更新成功
        """
        pass

    @abstractmethod
    async def degrade_old_memories(
        self, user_id: int, days_threshold: int = 30
    ) -> int:
        """降低长时间未访问的记忆的置信度

        Args:
            user_id: 用户ID
            days_threshold: 天数阈值

        Returns:
            降级的记忆数量
        """
        pass


class MemoryQueryService(ABC):
    """记忆查询服务接口

    用于复杂的查询场景（CQRS模式的查询端）。
    可选实现，简单场景可以直接使用MemoryRepository。
    """

    @abstractmethod
    async def get_memory_statistics(self, user_id: int) -> dict:
        """获取用户的记忆统计信息

        Args:
            user_id: 用户ID

        Returns:
            统计信息字典
            {
                "total_count": int,
                "active_count": int,
                "superseded_count": int,
                "by_type": {"world": 10, "experience": 5, ...},
                "avg_confidence": float,
                "avg_importance": float,
            }
        """
        pass

    @abstractmethod
    async def get_trending_entities(
        self, user_id: int, days: int = 30, limit: int = 10
    ) -> list[dict]:
        """获取热门实体

        Args:
            user_id: 用户ID
            days: 统计天数
            limit: 返回数量

        Returns:
            实体列表
            [
                {
                    "entity_uid": str,
                    "entity_type": str,
                    "entity_value": str,
                    "mention_count": int
                },
                ...
            ]
        """
        pass
