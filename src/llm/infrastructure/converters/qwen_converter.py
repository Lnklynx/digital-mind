"""Qwen/DashScope API 消息格式转换器"""
from __future__ import annotations
import json
from typing import Any

from src.llm.domain.messages import ChatMessage, ToolCall


class QwenConverter:
    """Qwen/DashScope API 消息格式转换器
    
    处理 ChatMessage 与 DashScope API 格式之间的转换。
    注意：DashScope API 要求 ToolMessage 必须紧跟在包含 tool_calls 的 AIMessage 之后。
    """

    def to_external(self, messages: list[ChatMessage]) -> list[dict[str, Any]]:
        """ChatMessage → DashScope dict 格式"""
        result = []
        prev_assistant_has_tool_calls = False
        pending_tool_call_ids = set()

        for msg in messages:
            if msg.role == "tool":
                # tool 消息必须紧跟在包含 tool_calls 的 assistant 消息之后
                if not prev_assistant_has_tool_calls:
                    raise ValueError(
                        f"发现孤立的 tool 消息（前面没有包含 tool_calls 的 assistant 消息）。"
                        f"这通常表示数据不一致，应该在数据加载层面处理。"
                    )
                # 检查 tool_call_id 是否匹配
                if msg.tool_call_id and msg.tool_call_id in pending_tool_call_ids:
                    pending_tool_call_ids.discard(msg.tool_call_id)
                result.append({
                    "role": "tool",
                    "content": self._format_content(msg),
                    "tool_call_id": msg.tool_call_id or ""
                })
                # 如果所有 tool_calls 都已响应，重置标志
                if not pending_tool_call_ids:
                    prev_assistant_has_tool_calls = False
            elif msg.role == "assistant":
                # 如果之前的 assistant 消息还有未响应的 tool_calls，说明数据不一致
                if prev_assistant_has_tool_calls and pending_tool_call_ids:
                    raise ValueError(
                        f"发现未响应的 tool_calls: {pending_tool_call_ids}。"
                        f"assistant 消息包含 tool_calls 但没有对应的 tool 消息，这通常表示数据不一致。"
                    )

                item: dict[str, Any] = {
                    "role": "assistant",
                    "content": self._format_content(msg)
                }
                if msg.tool_calls:
                    tool_call_ids = {tc.id for tc in msg.tool_calls}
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
                    pending_tool_call_ids = tool_call_ids.copy()
                    prev_assistant_has_tool_calls = True
                else:
                    prev_assistant_has_tool_calls = False
                result.append(item)
            elif msg.role == "system":
                result.append({"role": "system", "content": self._format_content(msg)})
                # system 消息不重置标志
            else:
                # user 消息：如果之前的 assistant 消息还有未响应的 tool_calls，说明数据不一致
                if prev_assistant_has_tool_calls and pending_tool_call_ids:
                    raise ValueError(
                        f"发现未响应的 tool_calls: {pending_tool_call_ids}。"
                        f"assistant 消息包含 tool_calls 但没有对应的 tool 消息，这通常表示数据不一致。"
                    )
                result.append({"role": "user", "content": self._format_content(msg)})
                prev_assistant_has_tool_calls = False
                pending_tool_call_ids.clear()

        # 最终验证：如果还有未响应的 tool_calls，说明数据不一致
        if pending_tool_call_ids:
            raise ValueError(
                f"发现未响应的 tool_calls: {pending_tool_call_ids}。"
                f"assistant 消息包含 tool_calls 但没有对应的 tool 消息，这通常表示数据不一致。"
            )

        return result

    def from_external(self, messages: list[dict[str, Any]]) -> list[ChatMessage]:
        """DashScope dict 格式 → ChatMessage"""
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

    def _format_content(self, msg: ChatMessage) -> str | list[dict[str, Any]]:
        """格式化消息内容，支持缓存标记

        如果消息带有 cache_control 属性，则使用结构化 content 格式
        否则返回简单字符串

        Args:
            msg: ChatMessage 对象

        Returns:
            如果有缓存控制，返回 list[dict]，否则返回 str
        """
        from src._shared.utils.logger import get_logger
        logger = get_logger(__name__)

        logger.debug(f"[QwenConverter] _format_content | role={msg.role}, has_cache_control={bool(msg.cache_control)}, cache_control={msg.cache_control}")

        if not msg.cache_control:
            return msg.content

        # 返回结构化 content 格式，支持 cache_control
        result = [
            {
                "type": "text",
                "text": msg.content,
                "cache_control": msg.cache_control
            }
        ]
        logger.info(f"[QwenConverter] 添加缓存标记 | role={msg.role}, cache_control={msg.cache_control}, result={result}")
        return result
