"""Ollama LLM Provider"""
from typing import AsyncIterator
import httpx
import json

from src._shared.domain import TokenUsage

from src._infrastructure.llm.domain.base import BaseLLM, LLMResponse
from src._infrastructure.llm.domain.requests import LLMRequest
from src._shared.domain import ToolCall
from src._infrastructure.llm.infrastructure.converters import OpenAIConverter
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class OllamaLLM(BaseLLM):
    """Ollama 本地模型适配（使用 OpenAI 兼容格式）"""

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "llama2"):
        self.base_url = base_url
        self.model = model
        self.client = httpx.AsyncClient(base_url=base_url, timeout=300.0)
        self._converter = OpenAIConverter()

    async def _chat(self, request: LLMRequest) -> LLMResponse:
        """异步调用 Ollama API"""
        try:
            formatted_messages = self._converter.to_external(request.messages)
            
            payload = {
                "model": self.model,
                "messages": formatted_messages,
                "temperature": request.temperature,
                "stream": False
            }
            
            if request.tools:
                payload["tools"] = request.tools
                payload["tool_choice"] = "auto"
            
            payload.update(request.extra_params)

            logger.info(f"[Ollama API] 调用开始 | model={self.model}, messages_count={len(formatted_messages)}")
            response = await self.client.post("/api/chat", json=payload)
            response.raise_for_status()
            result = response.json()
            logger.info(f"[Ollama API] 调用完成 | model={self.model}")

            content = result["message"].get("content", "")
            tool_calls = []
            
            if "tool_calls" in result["message"]:
                for tc in result["message"]["tool_calls"]:
                    try:
                        arguments = tc.get("function", {}).get("arguments", {})
                        if isinstance(arguments, str):
                            arguments = json.loads(arguments)
                        tool_calls.append(ToolCall(
                            id=tc.get("id", ""),
                            name=tc.get("function", {}).get("name", ""),
                            arguments=arguments
                        ))
                    except Exception:
                        continue
            
            # 解析 usage (Ollama)
            usage = None
            if "prompt_eval_count" in result or "eval_count" in result:
                usage = TokenUsage(
                    prompt_tokens=result.get("prompt_eval_count", 0),
                    completion_tokens=result.get("eval_count", 0),
                    total_tokens=result.get("prompt_eval_count", 0) + result.get("eval_count", 0)
                )
            
            return LLMResponse(content=content, tool_calls=tool_calls, usage=usage)
        except Exception as e:
            raise RuntimeError(f"Ollama API error: {str(e)}")

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """流式调用 Ollama API"""
        try:
            formatted_messages = self._converter.to_external(request.messages)

            payload = {
                "model": self.model,
                "messages": formatted_messages,
                "temperature": request.temperature,
                "stream": True
            }
            
            if request.tools:
                payload["tools"] = request.tools
                payload["tool_choice"] = "auto"

            payload.update(request.extra_params)
            
            async with self.client.stream("POST", "/api/chat", json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        data = json.loads(line)
                        if "message" in data and "content" in data["message"]:
                            yield data["message"]["content"]
        except Exception as e:
            raise RuntimeError(f"Ollama streaming error: {str(e)}")
