"""ContextWindow聚合根

上下文窗口是Context模块的核心聚合根，负责管理会话的上下文空间。
"""
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from src.agent_core.context.domain.value_objects import TokenBudget, CompressionThreshold, TurnWindow
from src.agent_core.context.domain.events import (
    ContextCompressed,
    ContextExhausted,
    ContextWindowCreated,
    MessageAddedToContext,
    DomainEvent,
)
from src._shared.utils.logger import get_logger
from src._shared.utils.token_counter import count_message_tokens

if TYPE_CHECKING:
    from src._shared.domain import ChatMessage
    from src.agent_core.context.domain.compression import CompressionStrategy

logger = get_logger(__name__)


@dataclass
class ContextWindow:
    """上下文窗口聚合根

    职责：
    1. 管理会话的Token预算和使用率
    2. 决策何时触发上下文压缩
    3. 检测上下文耗尽状态
    4. 管理消息列表及其轮次
    5. 发布领域事件

    业务规则：
    - Token使用率超过压缩阈值时触发压缩
    - 即使压缩后仍无空间时标记为"上下文耗尽"
    - 保留最近的N轮对话，压缩或丢弃更早的历史
    - 系统消息始终保留
    """

    # 聚合根标识
    conversation_uid: str

    # 值对象
    token_budget: TokenBudget
    compression_threshold: CompressionThreshold
    turn_window: TurnWindow

    # 当前状态
    messages: list["ChatMessage"] = field(default_factory=list)
    _current_tokens: int = 0
    _is_exhausted: bool = False

    # 领域事件
    _events: list[DomainEvent] = field(default_factory=list, repr=False)

    @classmethod
    def create(
            cls,
            conversation_uid: str,
            max_tokens: int = 40000,
            compression_threshold: float = 0.8,
            max_turns: int = 6,
    ) -> "ContextWindow":
        """创建新的上下文窗口

        Args:
            conversation_uid: 会话UID
            max_tokens: 最大token数
            compression_threshold: 压缩阈值（0.0-1.0）
            max_turns: 最大轮次数

        Returns:
            新的ContextWindow实例
        """
        window = cls(
            conversation_uid=conversation_uid,
            token_budget=TokenBudget(max_tokens),
            compression_threshold=CompressionThreshold(compression_threshold),
            turn_window=TurnWindow(max_turns),
            messages=[],
            _current_tokens=0,
            _is_exhausted=False,
            _events=[],
        )

        # 发布创建事件
        window._events.append(
            ContextWindowCreated(
                conversation_uid=conversation_uid,
                max_tokens=max_tokens,
                compression_threshold=compression_threshold,
                max_turns=max_turns,
            )
        )

        logger.info(
            f"创建上下文窗口 | conversation: {conversation_uid}, "
            f"max_tokens: {max_tokens}, threshold: {compression_threshold}"
        )

        return window

    def add_message(self, message: "ChatMessage") -> None:
        """添加消息到上下文

        Args:
            message: 要添加的消息

        Raises:
            ValueError: 如果上下文已耗尽
        """
        if self._is_exhausted:
            raise ValueError(f"上下文已耗尽，无法添加更多消息: {self.conversation_uid}")

        self.messages.append(message)
        message_tokens = count_message_tokens(message.content or "")
        self._current_tokens += message_tokens

        # 发布消息添加事件
        self._events.append(
            MessageAddedToContext(
                conversation_uid=self.conversation_uid,
                message_role=message.role,
                message_tokens=message_tokens,
                total_tokens=self._current_tokens,
                usage_ratio=self.usage_ratio,
            )
        )

        logger.info(
            f"添加消息到上下文 | role: {message.role}, "
            f"tokens: {message_tokens}, total: {self._current_tokens}"
        )

    def should_compress(self) -> bool:
        """判断是否应该压缩

        业务规则：当Token使用率超过压缩阈值时触发压缩

        Returns:
            是否应该压缩
        """
        usage = self.usage_ratio
        should = self.compression_threshold.should_compress(usage)

        if should:
            logger.info(
                f"上下文使用率({usage:.2%})超过阈值({self.compression_threshold.value:.2%})，需要压缩"
            )

        return should

    def is_exhausted(self) -> bool:
        """检查上下文是否已耗尽

        Returns:
            是否已耗尽
        """
        return self._is_exhausted

    def mark_exhausted(self, reason: str = "无法继续压缩") -> None:
        """标记上下文为已耗尽状态

        Args:
            reason: 耗尽原因
        """
        if not self._is_exhausted:
            self._is_exhausted = True

            # 发布耗尽事件
            self._events.append(
                ContextExhausted(
                    conversation_uid=self.conversation_uid,
                    current_tokens=self._current_tokens,
                    max_tokens=self.token_budget.max_tokens,
                    message_count=len(self.messages),
                    reason=reason,
                )
            )

            logger.warning(
                f"上下文已耗尽 | conversation: {self.conversation_uid}, "
                f"tokens: {self._current_tokens}/{self.token_budget.max_tokens}, "
                f"reason: {reason}"
            )

    async def compress(
            self, strategy: "CompressionStrategy", current_query: str = ""
    ) -> "CompressionResult":
        """执行上下文压缩

        Args:
            strategy: 压缩策略
            current_query: 当前查询

        Returns:
            压缩结果
        """
        from src.agent_core.context.domain.compression import CompressionResult

        if not self.messages:
            return CompressionResult(
                compressed_messages=[],
                original_count=0,
                compressed_count=0,
            )

        original_count = len(self.messages)
        original_tokens = self._current_tokens

        # 委托给压缩策略
        result = await strategy.compress(
            messages=self.messages,
            current_query=current_query,
            max_tokens=self.token_budget.max_tokens,
        )

        # 更新状态
        self.messages = result.compressed_messages
        self._current_tokens = sum(
            count_message_tokens(msg.content or "") for msg in self.messages
        )

        # 计算压缩的轮次数
        turns_compressed = original_count - result.compressed_count

        # 发布压缩事件
        self._events.append(
            ContextCompressed(
                conversation_uid=self.conversation_uid,
                original_message_count=original_count,
                compressed_message_count=result.compressed_count,
                original_tokens=original_tokens,
                compressed_tokens=self._current_tokens,
                compression_strategy=strategy.__class__.__name__,
                turns_compressed=turns_compressed,
                metadata=result.metadata,
            )
        )

        logger.info(
            f"上下文压缩完成 | "
            f"messages: {original_count} -> {result.compressed_count}, "
            f"tokens: {original_tokens} -> {self._current_tokens}"
        )

        # 检查是否仍然超出限制
        if result.context_exhausted or self.should_compress():
            self.mark_exhausted("压缩后仍超出Token限制")

        return result

    def compress_by_turns(self, keep_recent_turns: int) -> list["ChatMessage"]:
        """按轮次压缩（简单策略）

        保留最近N轮对话，丢弃更早的历史。

        Args:
            keep_recent_turns: 保留的轮次数

        Returns:
            压缩后的消息列表
        """
        if not self.messages:
            return []

        # 分离系统消息和对话消息
        system_msgs = [msg for msg in self.messages if msg.role == "system"]
        content_msgs = [msg for msg in self.messages if msg.role != "system"]

        # 按轮次分组
        turns = self._split_into_turns(content_msgs)

        # 只保留最近的N轮
        if len(turns) <= keep_recent_turns:
            return self.messages

        recent_turns = turns[-keep_recent_turns:]
        recent_messages = []
        for turn in recent_turns:
            recent_messages.extend(turn)

        # 构建新的消息列表
        compressed = system_msgs + recent_messages

        # 更新状态
        original_count = len(self.messages)
        self.messages = compressed
        self._current_tokens = sum(
            count_message_tokens(msg.content or "") for msg in compressed
        )

        # 发布事件
        self._events.append(
            ContextCompressed(
                conversation_uid=self.conversation_uid,
                original_message_count=original_count,
                compressed_message_count=len(compressed),
                original_tokens=self._current_tokens,  # 近似值
                compressed_tokens=self._current_tokens,
                compression_strategy="TurnWindow",
                turns_compressed=len(turns) - keep_recent_turns,
            )
        )

        return compressed

    def _split_into_turns(
            self, messages: list["ChatMessage"]
    ) -> list[list["ChatMessage"]]:
        """将消息按轮次分组

        一轮 = 从 user 消息到 assistant 最终回复的所有消息

        Args:
            messages: 消息列表

        Returns:
            轮次列表
        """
        turns = []
        current_turn = []

        for msg in messages:
            current_turn.append(msg)
            # assistant 回复且无工具调用 = 轮次结束
            if msg.role == "assistant" and not msg.has_tool_calls():
                turns.append(current_turn)
                current_turn = []

        # 未完成的轮次（当前进行中）
        if current_turn:
            turns.append(current_turn)

        return turns

    @property
    def usage_ratio(self) -> float:
        """当前Token使用率

        Returns:
            使用率（0.0-1.0+，可能超过1.0）
        """
        return self.token_budget.usage_ratio(self._current_tokens)

    @property
    def remaining_tokens(self) -> int:
        """剩余Token数

        Returns:
            剩余token数（如果为负表示超出预算）
        """
        return self.token_budget.remaining(self._current_tokens)

    @property
    def current_tokens(self) -> int:
        """当前Token数

        Returns:
            当前token数
        """
        return self._current_tokens

    def collect_events(self) -> list[DomainEvent]:
        """收集未发布的领域事件

        Returns:
            领域事件列表
        """
        events = self._events.copy()
        self._events.clear()
        return events

    def __repr__(self) -> str:
        return (
            f"ContextWindow("
            f"conversation={self.conversation_uid}, "
            f"tokens={self._current_tokens}/{self.token_budget.max_tokens}, "
            f"usage={self.usage_ratio:.2%}, "
            f"messages={len(self.messages)}, "
            f"exhausted={self._is_exhausted})"
        )


@dataclass
class CompressionResult:
    """压缩结果（用于兼容性）"""
    compressed_messages: list["ChatMessage"]
    original_count: int
    compressed_count: int
    compression_summary: str | None = None
    metadata: dict | None = None
    context_exhausted: bool = False
