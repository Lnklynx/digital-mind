"""Model Client - 对外统一接口门面"""
import time
import asyncio
import json
from typing import AsyncIterator, Callable, Awaitable

from src._infrastructure.llm.application.broker import model_broker
from src._infrastructure.llm.domain.base import BaseLLM, LLMResponse, ModelResponse
from src._infrastructure.llm.domain.requests import LLMRequest, ModelRequest
from src._shared.tracing import traceable
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

StreamCallback = Callable[[dict], Awaitable[None]]


class ModelClient:
    """模型客户端 - 业务方调用的唯一入口

    职责：
    1. 重试机制：单次请求的退避重试
    2. 监控统计：调用耗时、成功率

    降级逻辑由 ModelBroker 内部管理，Client 不感知
    """

    @traceable(name="model_invoke", run_type="llm")
    async def invoke(self, request: ModelRequest) -> ModelResponse:
        """统一调用接口"""
        model = request.model
        if not model:
            raise ValueError("ModelRequest.model 不能为空")

        last_exception = None
        for attempt in range(3):
            try:
                start_time = time.perf_counter()

                # Broker 内部处理健康追踪和降级
                response = await model_broker.invoke(request)

                duration = time.perf_counter() - start_time
                self._record_metrics(model, "invoke", duration, True)

                return response
            except Exception as e:
                last_exception = e
                logger.warning(f"Model {model} invoke attempt {attempt + 1} failed: {str(e)}")
                if attempt < 2:
                    await asyncio.sleep(1 * (attempt + 1))

        self._record_metrics(model, "invoke", 0, False)
        raise last_exception or RuntimeError(f"Model {model} call failed after retries")

    @traceable(name="llm_chat", run_type="llm")
    async def chat(self, request: LLMRequest) -> LLMResponse:
        """LLM 对话接口（兼容旧接口）"""
        response = await self.invoke(request)
        return LLMResponse(
            content=response.content or "",
            reasoning_content=response.reasoning_content or "",
            tool_calls=list(response.tool_calls) if response.tool_calls else [],
            usage=response.usage,
            metadata=response.extra,
        )

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """流式对话接口（仅 LLM）"""
        model = request.model
        if not model:
            raise ValueError("LLMRequest.model 不能为空")

        try:
            # 流式暂不支持降级追踪，直接获取实例
            instance = await model_broker._get_instance(model)
            if not isinstance(instance, BaseLLM):
                raise TypeError(f"Model {model} does not support streaming")
            async for chunk in instance.stream(request):
                yield chunk

            self._record_metrics(model, "stream", 0, True)
        except Exception as e:
            logger.error(f"Model {model} stream failed: {str(e)}")
            self._record_metrics(model, "stream", 0, False)
            raise

    async def stream_chat(
            self,
            request: LLMRequest,
            on_chunk: StreamCallback | None = None,
    ) -> LLMResponse:
        """流式对话接口（带回调）

        Args:
            request: LLM 请求
            on_chunk: 每次收到 chunk 时的回调函数，接收解析后的 chunk 数据

        Returns:
            LLMResponse: 累积的完整响应
        """
        model = request.model
        if not model:
            raise ValueError("LLMRequest.model 不能为空")

        logger.info(f"stream_chat 调用 | model: {model}, on_chunk: {on_chunk is not None}")

        accumulated_content = ""
        tool_calls_buffer: dict[str, dict] = {}
        reasoning_content = ""
        index_to_id: dict[int, str] = {}

        try:
            instance = await model_broker._get_instance(model)
            if not isinstance(instance, BaseLLM):
                raise TypeError(f"Model {model} does not support streaming")

            async for raw_chunk in instance.stream(request):
                chunk_data = self._parse_stream_chunk(
                    raw_chunk, tool_calls_buffer, index_to_id
                )
                if on_chunk and chunk_data:
                    await on_chunk(chunk_data)

                if chunk_data.get("type") == "text":
                    accumulated_content += chunk_data.get("content", "")
                elif chunk_data.get("type") == "reasoning":
                    reasoning_content += chunk_data.get("content", "")

            self._record_metrics(model, "stream_chat", 0, True)

            return LLMResponse(
                content=accumulated_content,
                reasoning_content=reasoning_content if reasoning_content else None,
                tool_calls=self._build_tool_calls(tool_calls_buffer),
            )

        except Exception as e:
            logger.error(f"Model {model} stream_chat failed: {str(e)}")
            self._record_metrics(model, "stream_chat", 0, False)
            raise

    @staticmethod
    def _parse_stream_chunk(
            raw_chunk: str,
            tool_calls_buffer: dict[str, dict],
            index_to_id: dict[int, str],
    ) -> dict:
        """解析流式 chunk

        Args:
            raw_chunk: 原始 chunk 字符串
            tool_calls_buffer: 工具调用缓冲（调用方持有，跨 chunk 累积）
            index_to_id: index→id 映射（调用方持有，跨 chunk 累积）

        Returns:
            解析后的 chunk 数据
        """
        try:
            chunk = json.loads(raw_chunk) if isinstance(raw_chunk, str) else raw_chunk
        except (json.JSONDecodeError, TypeError):
            return {"type": "text", "content": raw_chunk}

        delta = chunk.get("delta", {})
        content = delta.get("content")
        reasoning = delta.get("reasoning_content")

        # DashScope 原生格式可能返回 [{"text": "..."}]，统一为字符串
        if isinstance(content, list):
            content = "".join(
                item.get("text", "") if isinstance(item, dict) else str(item)
                for item in content
            )

        if reasoning:
            return {"type": "reasoning", "content": reasoning}

        if content:
            return {"type": "text", "content": content}

        tool_call = delta.get("tool_calls")
        if tool_call:
            for tc in tool_call:
                tc_index = tc.get("index", 0)
                tc_id = tc.get("id")

                if tc_id:
                    index_to_id[tc_index] = tc_id
                else:
                    tc_id = index_to_id.get(tc_index)

                if not tc_id:
                    continue

                if tc_id not in tool_calls_buffer:
                    tool_calls_buffer[tc_id] = {
                        "id": tc_id,
                        "name": "",
                        "arguments": "",
                    }

                func = tc.get("function", {})
                is_new = False

                if func.get("name"):
                    tool_calls_buffer[tc_id]["name"] = func["name"]
                    is_new = True

                if func.get("arguments"):
                    tool_calls_buffer[tc_id]["arguments"] += func["arguments"]

                # 首次出现 name 时返回 tool_call_start（附带可能同时到来的 arguments）
                if is_new:
                    return {
                        "type": "tool_call_start",
                        "tool_call_id": tc_id,
                        "tool_name": func["name"],
                    }
                if func.get("arguments"):
                    return {
                        "type": "tool_call_args",
                        "tool_call_id": tc_id,
                        "arguments": tool_calls_buffer[tc_id]["arguments"],
                    }

        return {}

    def _build_tool_calls(
            self, tool_calls_buffer: dict[str, dict]
    ) -> list:
        """从 buffer 构建 ToolCall 列表"""
        from src._shared.domain import ToolCall

        result = []
        for tc_id, tc_data in tool_calls_buffer.items():
            try:
                arguments = (
                    json.loads(tc_data["arguments"])
                    if tc_data["arguments"]
                    else {}
                )
            except json.JSONDecodeError:
                arguments = {"_raw": tc_data["arguments"]}

            if tc_data.get("name"):
                result.append(
                    ToolCall(
                        id=tc_id,
                        name=tc_data["name"],
                        arguments=arguments,
                    )
                )

        return result

    def invalidate(self, model: str | None = None):
        """失效缓存"""
        model_broker.invalidate(model)

    @staticmethod
    def _record_metrics(model: str, method: str, duration: float, success: bool):
        """记录调用统计信息"""
        status = "success" if success else "failed"
        if duration > 0:
            logger.info(f"[Model Metrics] {model} | {method} | {status} | {duration:.3f}s")
        else:
            logger.info(f"[Model Metrics] {model} | {method} | {status}")


# 全局唯一实例
model_client = ModelClient()
