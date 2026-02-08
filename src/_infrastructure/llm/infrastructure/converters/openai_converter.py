"""OpenAI API 消息格式转换器"""
from __future__ import annotations
import json
from typing import Any

from src._shared.domain import ChatMessage, ToolCall, TextContent, ImageContent


class OpenAIConverter:
    """OpenAI API 消息格式转换器
    
    处理 ChatMessage 与 OpenAI Chat Completion API 格式之间的转换。
    """

    def to_external(self, messages: list[ChatMessage]) -> list[dict[str, Any]]:
        """ChatMessage → OpenAI dict 格式"""
        result = []
        for msg in messages:
            # 格式化消息内容（支持多内容块）
            content = self._format_content(msg)

            item: dict[str, Any] = {"role": msg.role, "content": content}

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

    def _format_content(self, msg: ChatMessage) -> str | list[dict[str, Any]]:
        """格式化消息内容，支持多内容块（用于多模态）

        Args:
            msg: 消息对象

        Returns:
            字符串或内容块数组
        """
        # 如果是字符串，直接返回
        if isinstance(msg.content, str):
            return msg.content

        # 如果是多内容块，转换为 OpenAI 格式
        content_blocks = []
        for block in msg.content:
            if isinstance(block, TextContent):
                content_blocks.append({
                    "type": "text",
                    "text": block.text
                })
            elif isinstance(block, ImageContent):
                # OpenAI 图像格式
                if block.image_url:
                    content_blocks.append({
                        "type": "image_url",
                        "image_url": {
                            "url": block.image_url,
                            "detail": block.detail
                        }
                    })
                elif block.image_base64:
                    content_blocks.append({
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{block.media_type};base64,{block.image_base64}",
                            "detail": block.detail
                        }
                    })

        # 如果只有一个文本块，返回字符串
        if len(content_blocks) == 1 and content_blocks[0].get("type") == "text":
            return content_blocks[0]["text"]

        return content_blocks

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

