"""Google Gemini API 消息格式转换器"""
from __future__ import annotations
import base64
import uuid
from typing import Any

from src._shared.domain import ChatMessage, ToolCall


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
        system_instruction = "\n\n".join(msg.content for msg in system_messages) if system_messages else None

        result = []
        for msg in messages:
            if msg.role == "system":
                continue

            if msg.role == "assistant":
                parts = []

                if msg.content and msg.content.strip():
                    text_part = {"text": msg.content}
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
                                    "content": msg.content
                                }
                            }
                        }
                    ]
                })

            elif msg.role == "user":
                result.append({
                    "role": "user",
                    "parts": [{"text": msg.content}]
                })

        return system_instruction, result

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
