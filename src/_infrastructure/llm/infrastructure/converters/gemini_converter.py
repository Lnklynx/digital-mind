"""Google Gemini API 消息格式转换器"""
from __future__ import annotations
import base64
import uuid
from typing import Any

from src._shared.domain import ChatMessage, ToolCall, TextContent, ImageContent


class GeminiConverter:
    """Gemini API 消息格式转换器

    处理 ChatMessage 与 Gemini API 格式之间的转换。

    主要差异：
    1. System messages 作为 system_instruction 参数
    2. Role 只有 user/model（model 相当于 assistant）
    3. 使用 parts 数组，每个 part 可以是 text/functionCall/functionResponse
    4. Tool calls 使用 functionCall part
    5. Tool results 使用 functionResponse part
    """

    def to_external(self, messages: list[ChatMessage]) -> tuple[str | None, list[dict[str, Any]]]:
        """ChatMessage → Gemini dict 格式

        Returns:
            (system_instruction, contents): system instruction 和消息列表
        """
        system_messages = [msg for msg in messages if msg.role == "system"]
        # Gemini system instruction 只支持字符串，需要提取文本内容
        system_instruction = None
        if system_messages:
            text_parts = []
            for msg in system_messages:
                text_parts.append(msg.get_text_content())
            system_instruction = "\n\n".join(text_parts)

        result = []
        for msg in messages:
            if msg.role == "system":
                continue

            if msg.role == "assistant":
                parts = []

                # 提取文本内容
                text_content = msg.get_text_content()
                if text_content and text_content.strip():
                    text_part = {"text": text_content}
                    text_signature = msg.metadata.get("gemini_text_signature")
                    if text_signature:
                        if isinstance(text_signature, bytes):
                            text_part["thoughtSignature"] = base64.b64encode(text_signature).decode('utf-8')
                        else:
                            text_part["thoughtSignature"] = text_signature
                    parts.append(text_part)

                if msg.tool_calls:
                    tool_signatures = msg.metadata.get("gemini_tool_signatures", {})
                    for tc in msg.tool_calls:
                        func_part = {
                            "functionCall": {
                                "name": tc.name,
                                "args": tc.arguments
                            }
                        }
                        signature = tool_signatures.get(tc.id)
                        if signature:
                            if isinstance(signature, bytes):
                                func_part["thoughtSignature"] = base64.b64encode(signature).decode('utf-8')
                            else:
                                func_part["thoughtSignature"] = signature
                        else:
                            func_part["thoughtSignature"] = "skip_thoughtSignature_validator"
                        parts.append(func_part)

                if not parts:
                    parts.append({"text": ""})

                result.append({
                    "role": "model",
                    "parts": parts
                })

            elif msg.role == "tool":
                result.append({
                    "role": "user",
                    "parts": [
                        {
                            "functionResponse": {
                                "name": msg.tool_call_id or "",
                                "response": {
                                    "content": msg.content if isinstance(msg.content, str) else msg.get_text_content()
                                }
                            }
                        }
                    ]
                })

            elif msg.role == "user":
                # 格式化用户消息，支持多模态
                parts = self._format_user_parts(msg)
                result.append({
                    "role": "user",
                    "parts": parts
                })

        return system_instruction, result

    def _format_user_parts(self, msg: ChatMessage) -> list[dict[str, Any]]:
        """格式化用户消息的 parts，支持多模态

        Args:
            msg: 用户消息

        Returns:
            parts 数组
        """
        if isinstance(msg.content, str):
            return [{"text": msg.content}]

        # 多内容块
        parts = []
        for block in msg.content:
            if isinstance(block, TextContent):
                parts.append({"text": block.text})
            elif isinstance(block, ImageContent):
                # Gemini 图像格式
                if block.image_url:
                    # URL 格式（需要先下载）
                    parts.append({
                        "inline_data": {
                            "mime_type": block.media_type,
                            "data": block.image_url  # 注意：Gemini 可能需要 base64 数据
                        }
                    })
                elif block.image_base64:
                    parts.append({
                        "inline_data": {
                            "mime_type": block.media_type,
                            "data": block.image_base64
                        }
                    })

        return parts if parts else [{"text": ""}]

    def convert_tools(self, tools: list[dict]) -> dict[str, Any]:
        """转换 OpenAI tool 格式到 Gemini tool 格式

        OpenAI: {\"type\": \"function\", \"function\": {\"name\": \"...\", \"parameters\": {...}}}
        Gemini: {\"function_declarations\": [{\"name\": \"...\", \"parameters\": {...}}]}
        """
        function_declarations = []
        for tool in tools:
            if tool.get("type") == "function":
                func = tool.get("function", {})
                declaration = {
                    "name": func.get("name"),
                    "description": func.get("description", ""),
                    "parameters": func.get("parameters", {})
                }
                function_declarations.append(declaration)

        return {"function_declarations": function_declarations}

    def from_external(self, response) -> tuple[str, list[ToolCall] | None, dict[str, Any]]:
        """解析 Gemini 响应

        Returns:
            (content, tool_calls, metadata): 文本内容、工具调用列表和元数据
        """
        content_parts = []
        tool_calls = []
        metadata = {}
        tool_signatures = {}
        text_signature = None

        if not response.candidates:
            return "", None, metadata

        candidate = response.candidates[0]
        if not hasattr(candidate, 'content') or not candidate.content.parts:
            return "", None, metadata

        for part in candidate.content.parts:
            signature = None
            if hasattr(part, 'thoughtSignature') and part.thoughtSignature:
                signature = part.thoughtSignature

            if hasattr(part, 'text') and part.text:
                content_parts.append(part.text)
                if signature:
                    text_signature = signature

            if hasattr(part, 'function_call') and part.function_call:
                fc = part.function_call
                args = dict(fc.args) if hasattr(fc, 'args') else {}
                # 生成唯一 ID：使用 name + UUID 后缀
                tool_id = f"{fc.name}_{uuid.uuid4().hex[:8]}"
                tool_call = ToolCall(
                    id=tool_id,
                    name=fc.name,
                    arguments=args
                )
                tool_calls.append(tool_call)
                if signature:
                    tool_signatures[tool_id] = signature

        content = "".join(content_parts)

        if tool_signatures:
            metadata["gemini_tool_signatures"] = tool_signatures
        if text_signature:
            metadata["gemini_text_signature"] = text_signature

        return content, tool_calls if tool_calls else None, metadata
