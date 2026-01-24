"""消息类型 - 从共享内核重导出

类型定义已移至 src/_shared/domain/messages.py
此文件保留导出以便逐步迁移。
"""

from src._shared.domain.messages import ChatMessage, ToolCall, MessageRole

__all__ = ["ChatMessage", "ToolCall", "MessageRole"]
