"""共享消息类型定义

定义与框架无关的消息结构，作为系统内部的统一消息格式。
这些类型被多个界限上下文使用，属于共享内核。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Any

# 消息角色类型
MessageRole = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class ToolCall:
    """工具调用信息（不可变）

    Attributes:
        id: 工具调用的唯一标识符
        name: 工具名称
        arguments: 工具参数字典
    """

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    """系统内部标准消息类型（不可变）

    这是跨界限上下文共享的消息契约，被 agent_core、context、conversation 等模块使用。

    Attributes:
        role: 消息角色 (system/user/assistant/tool)
        content: 消息内容
        tool_calls: 工具调用元组，仅 assistant 消息可能包含
        tool_call_id: 工具调用 ID，仅 tool 消息需要
        db_id: 数据库消息 ID，用于压缩时追踪原始消息（可选）
        cache_control: 缓存控制配置（可选），由 LLM Provider 内部使用
        metadata: 消息元数据（可选），用于传递额外信息（如是否包含资源）
    """

    role: MessageRole
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    db_id: int | None = None
    cache_control: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def system(cls, content: str, *, db_id: int | None = None) -> ChatMessage:
        """创建系统消息"""
        return cls(role="system", content=content, db_id=db_id)

    @classmethod
    def user(cls, content: str, *, db_id: int | None = None) -> ChatMessage:
        """创建用户消息"""
        return cls(role="user", content=content, db_id=db_id)

    @classmethod
    def tool(cls, content: str, tool_call_id: str, *, db_id: int | None = None) -> ChatMessage:
        """创建工具响应消息"""
        return cls(role="tool", content=content, tool_call_id=tool_call_id, db_id=db_id)

    @classmethod
    def assistant(
        cls, content: str, tool_calls: list[ToolCall] | None = None, *, db_id: int | None = None
    ) -> ChatMessage:
        """创建助手消息"""
        return cls(
            role="assistant", content=content, tool_calls=tuple(tool_calls or []), db_id=db_id
        )

    def has_tool_calls(self) -> bool:
        """检查是否包含工具调用"""
        return bool(self.tool_calls)
