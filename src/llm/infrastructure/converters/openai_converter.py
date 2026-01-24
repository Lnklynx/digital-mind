"""OpenAI API 消息格式转换器"""
from __future__ import annotations
import json
from typing import Any

from src.llm.domain.messages import ChatMessage, ToolCall


class OpenAIConverter:
    """OpenAI API 消息格式转换器
    
    处理 ChatMessage 与 OpenAI Chat Completion API 格式之间的转换。
    """

    def to_external(self, messages: list[ChatMessage]) -> list[dict[str, Any]]:
        """ChatMessage → OpenAI dict 格式"""
        result = []
        for msg in messages:
            item: dict[str, Any] = {"role": msg.role, "content": msg.content}

            if msg.role == "assistant" and msg.tool_calls:
                item["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments, ensure_ascii=False)
                        }
                    }
                    for tc in msg.tool_calls
                ]

            if msg.role == "tool" and msg.tool_call_id:
                item["tool_call_id"] = msg.tool_call_id

            result.append(item)
        return result

    def from_external(self, messages: list[dict[str, Any]]) -> list[ChatMessage]:
        """OpenAI dict 格式 → ChatMessage"""
        result = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "") or ""

            if role == "assistant":
                tool_calls = []
                if "tool_calls" in msg and msg["tool_calls"]:
                    for tc in msg["tool_calls"]:
                        func = tc.get("function", {})
                        args_raw = func.get("arguments", "{}")
                        args = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
                        tool_calls.append(ToolCall(
                            id=tc.get("id", ""),
                            name=func.get("name", ""),
                            arguments=args
                        ))
                result.append(ChatMessage.assistant(content, tool_calls if tool_calls else None))
            elif role == "tool":
                result.append(ChatMessage.tool(
                    content=content,
                    tool_call_id=msg.get("tool_call_id", "")
                ))
            elif role == "system":
                result.append(ChatMessage.system(content))
            else:
                result.append(ChatMessage.user(content))

        return result

