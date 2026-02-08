"""Anthropic API 消息格式转换器"""
from __future__ import annotations
import json
from typing import Any

from src._shared.domain import ChatMessage, ToolCall, TextContent, ImageContent


class AnthropicConverter:
    """Anthropic API 消息格式转换器

    处理 ChatMessage 与 Anthropic Messages API 格式之间的转换。

    主要差异：
    1. System messages 作为独立参数，不在 messages 数组中
    2. Tool calls 使用 tool_use content blocks
    3. Tool results 使用 tool_result content blocks
    4. 消息必须是 user/assistant 交替
    """

    def to_external(self, messages: list[ChatMessage]) -> tuple[str | list[dict[str, Any]] | None, list[dict[str, Any]]]:
        """ChatMessage → Anthropic dict 格式

        Returns:
            (system_prompt, messages): system prompt（字符串或内容块数组）和消息列表
        """
        system_messages = [msg for msg in messages if msg.role == "system"]
        system_prompt = self._format_system_messages(system_messages) if system_messages else None

        result = []
        for msg in messages:
            if msg.role == "system":
                continue

            if msg.role == "assistant":
                content_blocks = []

                # 处理文本内容
                text_content = self._extract_text_content(msg)
                if text_content and text_content.strip():
                    content_blocks.append({
                        "type": "text",
                        "text": text_content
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
                            "content": msg.content if isinstance(msg.content, str) else self._extract_text_content(msg)
                        }
                    ]
                })

            elif msg.role == "user":
                # User 消息支持多内容块（文本 + 图像）
                user_content = self._format_user_content(msg)
                result.append({
                    "role": "user",
                    "content": user_content
                })

        result = self._ensure_alternating(result)
        result = self._validate_messages(result)

        return system_prompt, result

    def _format_system_messages(self, system_messages: list[ChatMessage]) -> str | list[dict[str, Any]]:
        """格式化系统消息，支持多内容块（用于 Prompt Caching）

        Args:
            system_messages: 系统消息列表

        Returns:
            字符串或内容块数组
        """
        if not system_messages:
            return None

        # 如果只有一条系统消息且是字符串，直接返回
        if len(system_messages) == 1 and isinstance(system_messages[0].content, str):
            return system_messages[0].content

        # 如果有多条消息或包含多内容块，需要合并
        all_blocks = []
        for msg in system_messages:
            if isinstance(msg.content, str):
                # 字符串内容转换为文本块
                all_blocks.append({
                    "type": "text",
                    "text": msg.content
                })
            else:
                # 多内容块，保持原始结构（包括 cache_control）
                for block in msg.content:
                    if isinstance(block, TextContent):
                        block_dict = {
                            "type": "text",
                            "text": block.text
                        }
                        # 保留 cache_control
                        if block.cache_control:
                            block_dict["cache_control"] = block.cache_control
                        all_blocks.append(block_dict)
                    elif isinstance(block, ImageContent):
                        # 处理图像内容块
                        image_block = {"type": "image"}
                        if block.image_url:
                            image_block["source"] = {
                                "type": "url",
                                "url": block.image_url
                            }
                        elif block.image_base64:
                            image_block["source"] = {
                                "type": "base64",
                                "media_type": block.media_type,
                                "data": block.image_base64
                            }
                        all_blocks.append(image_block)

        # 如果所有块都没有 cache_control，返回合并的字符串
        has_cache_control = any(block.get("cache_control") for block in all_blocks)
        if not has_cache_control and all(block.get("type") == "text" for block in all_blocks):
            return "\n\n".join(block["text"] for block in all_blocks)

        # 否则返回内容块数组
        return all_blocks

    def _format_user_content(self, msg: ChatMessage) -> str | list[dict[str, Any]]:
        """格式化用户消息内容，支持多模态

        Args:
            msg: 用户消息

        Returns:
            字符串或内容块数组
        """
        if isinstance(msg.content, str):
            return msg.content

        # 多内容块
        content_blocks = []
        for block in msg.content:
            if isinstance(block, TextContent):
                content_blocks.append({
                    "type": "text",
                    "text": block.text
                })
            elif isinstance(block, ImageContent):
                image_block = {"type": "image"}
                if block.image_url:
                    image_block["source"] = {
                        "type": "url",
                        "url": block.image_url
                    }
                elif block.image_base64:
                    image_block["source"] = {
                        "type": "base64",
                        "media_type": block.media_type,
                        "data": block.image_base64
                    }
                content_blocks.append(image_block)

        # 如果只有一个文本块，返回字符串
        if len(content_blocks) == 1 and content_blocks[0].get("type") == "text":
            return content_blocks[0]["text"]

        return content_blocks

    def _extract_text_content(self, msg: ChatMessage) -> str:
        """提取消息的纯文本内容

        Args:
            msg: 消息对象

        Returns:
            纯文本内容
        """
        return msg.get_text_content()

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
