"""Anthropic API 消息格式转换器"""
from __future__ import annotations
import json
from typing import Any

from src._shared.domain import ChatMessage, ToolCall


class AnthropicConverter:
    """Anthropic API 消息格式转换器

    处理 ChatMessage 与 Anthropic Messages API 格式之间的转换。

    主要差异：
    1. System messages 作为独立参数，不在 messages 数组中
    2. Tool calls 使用 tool_use content blocks
    3. Tool results 使用 tool_result content blocks
    4. 消息必须是 user/assistant 交替
    """

    def to_external(self, messages: list[ChatMessage]) -> tuple[str | None, list[dict[str, Any]]]:
        """ChatMessage → Anthropic dict 格式

        Returns:
            (system_prompt, messages): system prompt 和消息列表
        """
        system_messages = [msg for msg in messages if msg.role == "system"]
        system_prompt = "\n\n".join(msg.content for msg in system_messages) if system_messages else None

        result = []
        for msg in messages:
            if msg.role == "system":
                continue

            if msg.role == "assistant":
                content_blocks = []

                if msg.content and msg.content.strip():
                    content_blocks.append({
                        "type": "text",
                        "text": msg.content
                    })

                if msg.tool_calls:
                    for tc in msg.tool_calls:
                        content_blocks.append({
                            "type": "tool_use",
                            "id": tc.id,
                            "name": tc.name,
                            "input": tc.arguments
                        })

                if not content_blocks:
                    content_blocks.append({
                        "type": "text",
                        "text": ""
                    })

                result.append({
                    "role": "assistant",
                    "content": content_blocks
                })

            elif msg.role == "tool":
                result.append({
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": msg.tool_call_id,
                            "content": msg.content
                        }
                    ]
                })

            elif msg.role == "user":
                result.append({
                    "role": "user",
                    "content": msg.content
                })

        result = self._ensure_alternating(result)
        result = self._validate_messages(result)

        return system_prompt, result

    def _validate_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """验证并修复消息格式

        Anthropic API 要求：
        1. 消息列表不能为空
        2. 必须以 user 消息开头
        3. content 不能为空
        """
        if not messages:
            return messages

        if messages[0]["role"] != "user":
            messages.insert(0, {
                "role": "user",
                "content": "继续"
            })

        for msg in messages:
            content = msg.get("content")
            if not content:
                if msg["role"] == "user":
                    msg["content"] = "继续"
                else:
                    msg["content"] = [{"type": "text", "text": ""}]
            elif isinstance(content, str) and not content.strip():
                if msg["role"] == "user":
                    msg["content"] = "继续"
                else:
                    msg["content"] = [{"type": "text", "text": ""}]

        return messages

    def _ensure_alternating(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """确保消息是 user/assistant 交替的

        Anthropic API 要求消息必须交替，如果有连续的相同角色消息，需要合并
        """
        if not messages:
            return messages

        result = []
        for msg in messages:
            if not result or result[-1]["role"] != msg["role"]:
                result.append(msg)
            else:
                last_msg = result[-1]
                last_content = last_msg["content"]
                current_content = msg["content"]

                if isinstance(last_content, str) and isinstance(current_content, str):
                    last_msg["content"] = last_content + "\n\n" + current_content
                elif isinstance(last_content, str):
                    last_msg["content"] = [{"type": "text", "text": last_content}] + (
                        current_content if isinstance(current_content, list) else [{"type": "text", "text": current_content}]
                    )
                elif isinstance(current_content, str):
                    last_msg["content"] = last_content + [{"type": "text", "text": current_content}]
                else:
                    last_msg["content"] = last_content + current_content

        return result

    def convert_tools(self, tools: list[dict]) -> list[dict]:
        """转换 OpenAI tool 格式到 Anthropic tool 格式

        OpenAI: {"type": "function", "function": {"name": "...", "parameters": {...}}}
        Anthropic: {"name": "...", "input_schema": {...}}
        """
        result = []
        for tool in tools:
            if tool.get("type") == "function":
                func = tool.get("function", {})
                result.append({
                    "name": func.get("name"),
                    "description": func.get("description", ""),
                    "input_schema": func.get("parameters", {})
                })
        return result

    def from_external(self, response) -> tuple[str, list[ToolCall] | None]:
        """解析 Anthropic 响应

        Returns:
            (content, tool_calls): 文本内容和工具调用列表
        """
        content_parts = []
        tool_calls = []

        for block in response.content:
            if block.type == "text":
                content_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append(ToolCall(
                    id=block.id,
                    name=block.name,
                    arguments=block.input
                ))

        content = "".join(content_parts)
        return content, tool_calls if tool_calls else None
