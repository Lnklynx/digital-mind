"""LangChain 消息格式转换器"""
from __future__ import annotations
from typing import Any

from langchain_core.messages import (
    BaseMessage, HumanMessage, AIMessage, SystemMessage, ToolMessage
)

from src.llm.domain.messages import ChatMessage, ToolCall


class LangChainConverter:
    """LangChain 消息格式转换器
    
    处理 ChatMessage 与 LangChain BaseMessage 之间的双向转换。
    用于与 LangGraph 等 LangChain 生态组件交互。
    """

    def to_external(self, messages: list[ChatMessage]) -> list[BaseMessage]:
        """ChatMessage → LangChain BaseMessage"""
        result: list[BaseMessage] = []
        for msg in messages:
            if msg.role == "system":
                result.append(SystemMessage(content=msg.content))
            elif msg.role == "user":
                result.append(HumanMessage(content=msg.content))
            elif msg.role == "assistant":
                ai_msg = AIMessage(content=msg.content)
                if msg.tool_calls:
                    ai_msg.tool_calls = [
                        {"id": tc.id, "name": tc.name, "args": tc.arguments}
                        for tc in msg.tool_calls
                    ]
                result.append(ai_msg)
            elif msg.role == "tool":
                result.append(ToolMessage(
                    content=msg.content,
                    tool_call_id=msg.tool_call_id or ""
                ))
        return result

    def from_external(self, messages: list[BaseMessage]) -> list[ChatMessage]:
        """LangChain BaseMessage → ChatMessage"""
        result: list[ChatMessage] = []
        for msg in messages:
            class_name = msg.__class__.__name__

            if class_name == "SystemMessage":
                result.append(ChatMessage.system(str(msg.content)))
            elif class_name == "HumanMessage":
                result.append(ChatMessage.user(str(msg.content)))
            elif class_name == "AIMessage":
                tool_calls = self._extract_tool_calls(msg)
                result.append(ChatMessage.assistant(
                    str(msg.content),
                    tool_calls if tool_calls else None
                ))
            elif class_name == "ToolMessage":
                result.append(ChatMessage.tool(
                    content=str(msg.content),
                    tool_call_id=getattr(msg, "tool_call_id", "") or ""
                ))
            else:
                # 未知类型默认作为 user 消息
                result.append(ChatMessage.user(str(msg.content)))

        return result

    @staticmethod
    def _extract_tool_calls(msg: Any) -> list[ToolCall]:
        """从 AIMessage 中提取工具调用信息"""
        if not hasattr(msg, "tool_calls") or not msg.tool_calls:
            return []

        tool_calls = []
        for tc in msg.tool_calls:
            if isinstance(tc, dict):
                tool_calls.append(ToolCall(
                    id=tc.get("id", ""),
                    name=tc.get("name", ""),
                    arguments=tc.get("args", tc.get("arguments", {}))
                ))
            else:
                # 对象格式
                tool_calls.append(ToolCall(
                    id=getattr(tc, "id", ""),
                    name=getattr(tc, "name", ""),
                    arguments=getattr(tc, "args", getattr(tc, "arguments", {}))
                ))
        return tool_calls
