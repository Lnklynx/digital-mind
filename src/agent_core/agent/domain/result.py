"""Agent执行结果领域模型

定义Agent执行后的结果结构
"""
from dataclasses import dataclass, field
from typing import Any

from src._shared.domain import ChatMessage


@dataclass
class PendingUserInput:
    """待处理的用户输入请求

    当Agent需要用户输入时使用
    """
    prompt: str
    context: dict[str, Any] = field(default_factory=dict)


@dataclass
class AgentResult:
    """Agent执行结果

    表示Agent执行完成后的结果，包含最终状态和输出。
    """
    # 任务标识
    task_id: str
    conversation_id: str

    # 最终消息列表
    messages: list[ChatMessage]

    # 是否需要用户输入
    needs_user_input: bool = False
    pending_input: PendingUserInput | None = None

    # 迭代次数
    iteration_count: int = 0

    # 执行状态
    state: dict[str, Any] = field(default_factory=dict)

    # 元数据
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def last_message(self) -> ChatMessage | None:
        """获取最后一条消息"""
        return self.messages[-1] if self.messages else None

    @property
    def is_completed(self) -> bool:
        """是否已完成（不需要用户输入）"""
        return not self.needs_user_input

    @classmethod
    def create(
            cls,
            task_id: str,
            conversation_id: str,
            messages: list[ChatMessage],
            **kwargs
    ) -> "AgentResult":
        """创建结果实例

        Args:
            task_id: 任务ID
            conversation_id: 会话ID
            messages: 消息列表
            **kwargs: 其他参数

        Returns:
            AgentResult实例
        """
        return cls(
            task_id=task_id,
            conversation_id=conversation_id,
            messages=messages,
            **kwargs
        )
