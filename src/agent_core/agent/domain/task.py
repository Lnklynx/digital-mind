"""Agent任务领域模型

定义Agent执行的任务结构
"""
from dataclasses import dataclass, field
from typing import Any

from src._shared.domain import ChatMessage


@dataclass
class AgentTask:
    """Agent任务

    表示Agent需要执行的任务，包含所有必要的上下文信息。
    """
    # 任务标识
    task_id: str
    conversation_id: str

    # 消息历史
    messages: list[ChatMessage]

    # 执行配置（可选）
    scope: dict[str, Any] = field(default_factory=dict)

    # 资源ID列表（可选）
    resource_ids: list[str] = field(default_factory=list)

    # 迭代计数
    iteration_count: int = 0

    # 流式输出配置（优先级高于 Agent 配置）
    enable_streaming: bool = False

    # 元数据
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        task_id: str,
        conversation_id: str,
        messages: list[ChatMessage],
        enable_streaming: bool = False,
        **kwargs
    ) -> "AgentTask":
        """创建任务实例

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
            messages: 消息历史
            enable_streaming: 是否启用流式输出
            **kwargs: 其他参数

        Returns:
            AgentTask实例
        """
        return cls(
            task_id=task_id,
            conversation_id=conversation_id,
            messages=messages,
            enable_streaming=enable_streaming,
            **kwargs
        )
