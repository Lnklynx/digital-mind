"""Memory领域事件

领域事件表示领域中发生的重要业务事实。
"""
from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4


@dataclass
class DomainEvent:
    """领域事件基类"""

    event_id: str
    event_type: str
    occurred_at: datetime

    def __init__(self, event_type: str):
        self.event_id = uuid4().hex
        self.event_type = event_type
        self.occurred_at = datetime.now()


@dataclass
class MemoryRetained(DomainEvent):
    """记忆被保留事件

    当新记忆被创建并保存时发布。
    """

    memory_uid: str
    user_id: int
    content: str
    confidence: float
    importance: float
    memory_type: str

    def __init__(
            self,
            memory_uid: str,
            user_id: int,
            content: str,
            confidence: float,
            importance: float,
            memory_type: str,
    ):
        super().__init__("memory.retained")
        self.memory_uid = memory_uid
        self.user_id = user_id
        self.content = content
        self.confidence = confidence
        self.importance = importance
        self.memory_type = memory_type


@dataclass
class MemorySuperseded(DomainEvent):
    """记忆被替代事件

    当旧记忆被新记忆替代时发布。
    """

    old_memory_uid: str
    new_memory_uid: str
    reason: str
    old_version: int
    new_version: int

    def __init__(
            self,
            old_memory_uid: str,
            new_memory_uid: str,
            reason: str,
            old_version: int,
            new_version: int,
    ):
        super().__init__("memory.superseded")
        self.old_memory_uid = old_memory_uid
        self.new_memory_uid = new_memory_uid
        self.reason = reason
        self.old_version = old_version
        self.new_version = new_version


@dataclass
class MemoryDegraded(DomainEvent):
    """记忆降级事件

    当记忆的置信度降低到阈值以下时发布。
    """

    memory_uid: str
    old_confidence: float
    new_confidence: float
    reason: str

    def __init__(
            self,
            memory_uid: str,
            old_confidence: float,
            new_confidence: float,
            reason: str,
    ):
        super().__init__("memory.degraded")
        self.memory_uid = memory_uid
        self.old_confidence = old_confidence
        self.new_confidence = new_confidence
        self.reason = reason


@dataclass
class MemoryUpdated(DomainEvent):
    """记忆更新事件

    当记忆内容被更新时发布。
    """

    memory_uid: str
    old_content: str
    new_content: str
    new_version: int

    def __init__(
            self,
            memory_uid: str,
            old_content: str,
            new_content: str,
            new_version: int,
    ):
        super().__init__("memory.updated")
        self.memory_uid = memory_uid
        self.old_content = old_content
        self.new_content = new_content
        self.new_version = new_version


@dataclass
class MemoryAccessed(DomainEvent):
    """记忆被访问事件

    当记忆被检索并访问时发布。
    """

    memory_uid: str
    user_id: int
    access_count: int

    def __init__(
            self,
            memory_uid: str,
            user_id: int,
            access_count: int,
    ):
        super().__init__("memory.accessed")
        self.memory_uid = memory_uid
        self.user_id = user_id
        self.access_count = access_count
