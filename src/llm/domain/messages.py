"""系统内部标准消息类型定义

定义与框架无关的消息结构，作为系统内部的统一消息格式。
与外部系统（LangChain、OpenAI API 等）的交互通过 converters 模块进行转换。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Literal, Any


@dataclass(frozen=True)
class ToolCall:
    """工具调用信息（不可变）"""
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    """系统内部标准消息类型（不可变）

    Attributes:
        role: 消息角色 (system/user/assistant/tool)
        content: str
        tool_calls: 工具调用元组，仅 assistant 消息可能包含
        tool_call_id: 工具调用 ID，仅 tool 消息需要
        db_id: 数据库消息 ID，用于压缩时追踪原始消息（可选）
        cache_control: 缓存控制配置（可选），由 LLM Provider 内部使用
        metadata: 消息元数据（可选），用于传递额外信息（如是否包含资源）
    """
    role: Literal["system", "user", "assistant", "tool"]
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    db_id: int | None = None
    cache_control: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def system(cls, content: str) -> ChatMessage:
        return cls(role="system", content=content)

    @classmethod
    def user(cls, content: str) -> ChatMessage:
        return cls(role="user", content=content)

    @classmethod
    def tool(cls, content: str, tool_call_id: str) -> ChatMessage:
        return cls(role="tool", content=content, tool_call_id=tool_call_id)

    @classmethod
    def assistant(cls, content: str, tool_calls: list[ToolCall] | None = None) -> ChatMessage:
        return cls(role="assistant", content=content, tool_calls=tuple(tool_calls or []))

    def has_tool_calls(self) -> bool:
        return bool(self.tool_calls)
