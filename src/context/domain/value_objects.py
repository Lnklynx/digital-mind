"""Context领域值对象

定义Context模块的不可变值对象。
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class TokenBudget:
    """Token预算值对象

    封装上下文的Token预算限制。
    """
    max_tokens: int

    def __post_init__(self):
        if self.max_tokens <= 0:
            raise ValueError(f"Token预算必须大于0: {self.max_tokens}")
        if self.max_tokens > 1_000_000:
            raise ValueError(f"Token预算超出合理范围: {self.max_tokens}")

    def is_exceeded(self, current_tokens: int) -> bool:
        """检查是否超出预算

        Args:
            current_tokens: 当前token数

        Returns:
            是否超出预算
        """
        return current_tokens > self.max_tokens

    def remaining(self, current_tokens: int) -> int:
        """计算剩余token数

        Args:
            current_tokens: 当前token数

        Returns:
            剩余token数（如果为负表示超出预算）
        """
        return self.max_tokens - current_tokens

    def usage_ratio(self, current_tokens: int) -> float:
        """计算使用率

        Args:
            current_tokens: 当前token数

        Returns:
            使用率（0.0-1.0+，可能超过1.0）
        """
        return current_tokens / self.max_tokens

    def with_reserve(self, reserve_tokens: int) -> "TokenBudget":
        """创建带预留的新预算

        Args:
            reserve_tokens: 预留token数

        Returns:
            新的TokenBudget（扣除预留后）
        """
        if reserve_tokens < 0:
            raise ValueError(f"预留token数不能为负: {reserve_tokens}")
        if reserve_tokens >= self.max_tokens:
            raise ValueError(f"预留token数({reserve_tokens})不能超过最大值({self.max_tokens})")

        return TokenBudget(self.max_tokens - reserve_tokens)


@dataclass(frozen=True)
class CompressionThreshold:
    """压缩阈值值对象

    定义触发上下文压缩的阈值（使用率百分比）。
    """
    value: float

    def __post_init__(self):
        if not 0.0 < self.value <= 1.0:
            raise ValueError(f"压缩阈值必须在0.0~1.0之间: {self.value}")

    def should_compress(self, usage_ratio: float) -> bool:
        """判断是否应该压缩

        Args:
            usage_ratio: 当前使用率（0.0-1.0+）

        Returns:
            是否应该压缩
        """
        return usage_ratio > self.value

    def is_close_to_limit(self, usage_ratio: float, margin: float = 0.05) -> bool:
        """判断是否接近阈值

        Args:
            usage_ratio: 当前使用率
            margin: 边界值（默认5%）

        Returns:
            是否接近阈值
        """
        return usage_ratio > (self.value - margin)


@dataclass(frozen=True)
class TurnWindow:
    """轮次窗口值对象

    定义保留的对话轮次数量。
    """
    max_turns: int

    def __post_init__(self):
        if self.max_turns <= 0:
            raise ValueError(f"轮次窗口必须大于0: {self.max_turns}")
        if self.max_turns > 100:
            raise ValueError(f"轮次窗口过大: {self.max_turns}")

    def should_keep_turn(self, turn_index: int, total_turns: int) -> bool:
        """判断是否应该保留某轮次

        Args:
            turn_index: 轮次索引（从0开始）
            total_turns: 总轮次数

        Returns:
            是否应该保留
        """
        if total_turns <= self.max_turns:
            return True

        # 只保留最近的max_turns轮
        keep_from_index = total_turns - self.max_turns
        return turn_index >= keep_from_index

    def turns_to_compress(self, total_turns: int) -> int:
        """计算需要压缩的轮次数

        Args:
            total_turns: 总轮次数

        Returns:
            需要压缩的轮次数
        """
        if total_turns <= self.max_turns:
            return 0
        return total_turns - self.max_turns
