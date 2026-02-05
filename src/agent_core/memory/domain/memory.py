"""Memory聚合根

聚合根是DDD中的核心概念，负责：
1. 封装记忆的状态和生命周期
2. 保护记忆的业务不变性
3. 发布领域事件
"""
from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4
from typing import TYPE_CHECKING

from .value_objects import Confidence, Importance, EntityLink
from .entity_info import EntityInfo

if TYPE_CHECKING:
    pass


class InvalidOperationError(Exception):
    """无效操作错误"""
    pass


@dataclass
class Memory:
    """记忆聚合根

    职责:
    1. 封装记忆的状态和生命周期
    2. 保护记忆的业务不变性
    3. 发布领域事件
    """

    # 标识
    id: str  # 内部ID
    memory_id: str  # 业务唯一标识
    user_id: str

    # 核心内容
    content: str
    memory_type: str  # world, experience, opinion, observation

    # 业务属性（使用值对象）
    confidence: Confidence
    importance: Importance
    entities: list[EntityLink]

    # 版本管理
    version: int
    superseded_by: str | None  # 被哪个记忆替代
    superseded_at: datetime | None  # 被替代时间

    # 访问统计
    last_accessed_at: datetime

    # 时间戳
    created_at: datetime
    updated_at: datetime

    # 有默认值的字段必须在最后
    access_count: int = 0
    metadata: dict = field(default_factory=dict)

    # 领域事件 (未发布)
    _events: list = field(default_factory=list, repr=False)

    @classmethod
    def create(
            cls,
            user_id: str,
            content: str,
            memory_type: str,
            confidence: float,
            importance: float,
            entity_infos: list[EntityInfo] | None = None,
            metadata: dict | None = None,
    ) -> "Memory":
        """工厂方法 - 创建新记忆

        Args:
            user_id: 用户ID
            content: 记忆内容
            memory_type: 记忆类型
            confidence: 置信度 (0.0 ~ 1.0)
            importance: 重要性 (0.0 ~ 1.0)
            entity_infos: 实体信息列表（用于创建实体）
            metadata: 元数据（如conversation_id, source_type等）

        Returns:
            Memory实例
        """
        memory_id = uuid4().hex
        now = datetime.now()

        memory = cls(
            id="",  # 由Repository设置
            memory_id=memory_id,
            user_id=user_id,
            content=content,
            memory_type=memory_type,
            confidence=Confidence(confidence),
            importance=Importance(importance),
            entities=[],  # 初始为空，由仓储层填充
            version=1,
            superseded_by=None,
            superseded_at=None,
            created_at=now,
            updated_at=now,
            last_accessed_at=now,
            access_count=0,
            metadata=metadata or {},
        )

        # 将 entity_infos 存储在 metadata 中，传递给仓储层
        if entity_infos:
            memory.metadata["_entity_infos"] = entity_infos

        # 发布领域事件
        from .events import MemoryRetained
        memory._events.append(
            MemoryRetained(
                memory_id=memory_id,
                user_id=user_id,
                content=content,
                confidence=confidence,
                importance=importance,
                memory_type=memory_type,
            )
        )

        return memory

    def supersede_by(self, new_memory: "Memory") -> None:
        """被新记忆替代

        业务规则:
        1. 只能替代一次
        2. 新记忆的version必须更高

        Args:
            new_memory: 新记忆

        Raises:
            InvalidOperationError: 违反业务规则时
        """
        if self.superseded_by is not None:
            raise InvalidOperationError(
                f"记忆 {self.memory_id} 已被 {self.superseded_by} 替代，不能重复替代"
            )

        if new_memory.version <= self.version:
            raise InvalidOperationError(
                f"新记忆的版本 ({new_memory.version}) 必须高于当前版本 ({self.version})"
            )

        self.superseded_by = new_memory.memory_id
        self.superseded_at = datetime.now()

        # 发布领域事件
        from .events import MemorySuperseded
        self._events.append(
            MemorySuperseded(
                old_memory_id=self.memory_id,
                new_memory_id=new_memory.memory_id,
                reason="冲突解决",
                old_version=self.version,
                new_version=new_memory.version,
            )
        )

    def degrade_confidence(self, days_passed: int) -> None:
        """降低置信度

        业务规则: 每30天降低10%置信度

        Args:
            days_passed: 经过的天数
        """
        if days_passed < 0:
            raise ValueError(f"经过的天数不能为负数: {days_passed}")

        decay_factor = 0.1 * (days_passed / 30)
        old_confidence = self.confidence.value
        self.confidence = self.confidence.decay(decay_factor)

        # 如果置信度降到很低，发布事件
        if self.confidence.is_low() and old_confidence >= 0.3:
            from .events import MemoryDegraded
            self._events.append(
                MemoryDegraded(
                    memory_id=self.memory_id,
                    old_confidence=old_confidence,
                    new_confidence=self.confidence.value,
                    reason=f"自动衰减 ({days_passed}天未访问)",
                )
            )

    def access(self) -> None:
        """访问记忆 - 更新最后访问时间和访问计数"""
        self.last_accessed_at = datetime.now()
        self.access_count += 1

    def update_content(self, new_content: str) -> None:
        """更新记忆内容

        Args:
            new_content: 新内容
        """
        if not new_content or not new_content.strip():
            raise ValueError("记忆内容不能为空")

        old_content = self.content
        self.content = new_content
        self.version += 1

        from .events import MemoryUpdated
        self._events.append(
            MemoryUpdated(
                memory_id=self.memory_id,
                old_content=old_content,
                new_content=new_content,
                new_version=self.version,
            )
        )

    def add_entity_link(self, entity_link: EntityLink) -> None:
        """添加实体链接

        Args:
            entity_link: 实体链接
        """
        # 检查是否已存在
        for existing in self.entities:
            if existing.entity_id == entity_link.entity_id:
                return  # 已存在，不重复添加

        self.entities.append(entity_link)

    def remove_entity_link(self, entity_id: str) -> None:
        """移除实体链接

        Args:
            entity_id: 实体UID
        """
        self.entities = [e for e in self.entities if e.entity_id != entity_id]

    def is_active(self) -> bool:
        """是否活跃（未被替代）"""
        return self.superseded_by is None

    def is_recent(self, days_threshold: int = 30) -> bool:
        """是否最近访问过

        Args:
            days_threshold: 天数阈值

        Returns:
            是否在阈值天数内访问过
        """
        days_since_access = (datetime.now() - self.last_accessed_at).days
        return days_since_access <= days_threshold

    def collect_events(self) -> list:
        """收集未发布的领域事件

        Returns:
            领域事件列表
        """
        events = self._events.copy()
        self._events.clear()
        return events

    def __repr__(self) -> str:
        return (
            f"Memory(uid={self.memory_id[:8]}..., "
            f"type={self.memory_type}, "
            f"confidence={self.confidence.value:.2f}, "
            f"importance={self.importance.value:.2f}, "
            f"version={self.version})"
        )
