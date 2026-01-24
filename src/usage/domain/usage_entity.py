"""LLM Usage Entity

封装 LLM 使用记录的领域实体。
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class LLMUsageEntity:
    """LLM使用记录实体

    职责：表示单次LLM调用的Token消耗

    Attributes:
        id: 数据库主键（可选，持久化后才有）
        conversation_uid: 会话UID
        task_id: 任务ID（可选）
        model: 模型名称
        prompt_tokens: Prompt token数
        completion_tokens: Completion token数
        total_tokens: 总token数
        cached_tokens: 缓存token数（可选）
        cache_creation_tokens: 缓存创建token数（可选）
        iteration: 迭代次数（可选）
        scene: 调用场景（agent_core/summary等）
        created_at: 创建时间
    """
    conversation_uid: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    scene: str = "agent_core"
    task_id: Optional[str] = None
    iteration: Optional[int] = None
    cached_tokens: Optional[int] = None
    cache_creation_tokens: Optional[int] = None
    id: Optional[int] = None
    created_at: Optional[datetime] = None

    def to_dict(self) -> dict:
        """转换为字典

        Returns:
            字典表示
        """
        return {
            "id": self.id,
            "conversation_uid": self.conversation_uid,
            "task_id": self.task_id,
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "cached_tokens": self.cached_tokens,
            "cache_creation_tokens": self.cache_creation_tokens,
            "iteration": self.iteration,
            "scene": self.scene,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "LLMUsageEntity":
        """从字典创建实体

        Args:
            data: 字典数据

        Returns:
            LLMUsageEntity对象
        """
        return cls(
            id=data.get("id"),
            conversation_uid=data["conversation_uid"],
            task_id=data.get("task_id"),
            model=data["model"],
            prompt_tokens=data["prompt_tokens"],
            completion_tokens=data["completion_tokens"],
            total_tokens=data["total_tokens"],
            cached_tokens=data.get("cached_tokens"),
            cache_creation_tokens=data.get("cache_creation_tokens"),
            iteration=data.get("iteration"),
            scene=data.get("scene", "agent_core"),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
        )
