"""Agent执行状态值对象

ExecutionState封装Agent执行过程中的中间状态。
作为值对象，它是不可变的（使用frozen=True）。
"""
from dataclasses import dataclass
from typing import TYPE_CHECKING

from src._infrastructure.llm import LLMResponse

if TYPE_CHECKING:
    from src._shared.domain import ChatMessage


@dataclass(frozen=True)
class ExecutionState:
    """执行状态值对象

    封装Agent执行过程中的中间状态。
    每次状态变化都创建新的ExecutionState对象（不可变）。
    """

    # 当前消息列表
    messages: tuple  # 使用tuple保持不可变性

    # 迭代次数
    iteration: int

    # 是否完成
    is_completed: bool

    # 是否需要用户输入
    needs_user_input: bool

    # 待处理的用户输入
    pending_input: "PendingUserInput | None" = None

    # 最后的LLM响应
    last_response: "LLMResponse | None" = None

    @classmethod
    def initial(cls, messages: list["ChatMessage"]) -> "ExecutionState":
        """创建初始状态

        Args:
            messages: 初始消息列表

        Returns:
            初始ExecutionState
        """
        return cls(
            messages=tuple(messages),
            iteration=0,
            is_completed=False,
            last_response=None,
            pending_input=None,
            needs_user_input=False,
        )

    def with_llm_response(
            self, response: "LLMResponse"
    ) -> "ExecutionState":
        """添加LLM响应，返回新状态

        Args:
            response: LLM响应

        Returns:
            新的ExecutionState
        """
        from src._shared.domain import ChatMessage

        # 构建assistant消息，传递 metadata
        assistant_msg = ChatMessage(
            role="assistant",
            content=response.content,
            tool_calls=tuple(response.tool_calls) if response.tool_calls else (),
            metadata=response.metadata,
        )

        # 创建新的消息列表
        new_messages = list(self.messages) + [assistant_msg]

        # 判断是否完成（无工具调用）
        is_completed = not response.has_tool_calls()

        return ExecutionState(
            messages=tuple(new_messages),
            iteration=self.iteration + 1,
            is_completed=is_completed,
            needs_user_input=self.needs_user_input,
            pending_input=self.pending_input,
            last_response=response,
        )

    def with_tool_results(
            self,
            tool_messages: list["ChatMessage"],
            pending_input: "PendingUserInput | None" = None,
    ) -> "ExecutionState":
        """添加工具执行结果，返回新状态

        Args:
            tool_messages: 工具执行结果消息列表
            pending_input: 待处理的用户输入（如果有）

        Returns:
            新的ExecutionState
        """
        # 创建新的消息列表
        new_messages = list(self.messages) + tool_messages

        return ExecutionState(
            messages=tuple(new_messages),
            iteration=self.iteration,
            is_completed=self.is_completed,
            needs_user_input=pending_input is not None,
            pending_input=pending_input,
            last_response=self.last_response,
        )

    def should_stop(self, max_iterations: int) -> bool:
        """判断是否应该停止执行

        Args:
            max_iterations: 最大迭代次数

        Returns:
            是否应该停止
        """
        # 停止条件：
        # 1. 已完成（LLM未返回工具调用）
        # 2. 需要用户输入
        # 3. 达到最大迭代次数
        return (
                self.is_completed
                or self.needs_user_input
                or self.iteration >= max_iterations
        )

    def has_reached_max_iterations(self, max_iterations: int) -> bool:
        """是否达到最大迭代次数

        Args:
            max_iterations: 最大迭代次数

        Returns:
            是否达到最大迭代次数
        """
        return self.iteration >= max_iterations

    def to_dict(self) -> dict:
        """转换为字典（用于序列化）

        Returns:
            状态字典
        """
        return {
            "iteration": self.iteration,
            "is_completed": self.is_completed,
            "needs_user_input": self.needs_user_input,
            "message_count": len(self.messages),
        }

    def __repr__(self) -> str:
        return (
            f"ExecutionState("
            f"iteration={self.iteration}, "
            f"completed={self.is_completed}, "
            f"needs_input={self.needs_user_input}, "
            f"messages={len(self.messages)})"
        )
