"""Model Client - 对外统一接口门面"""
import time
import asyncio
from typing import AsyncIterator

from src._infrastructure.llm.application.broker import get_model_broker
from src._infrastructure.llm.domain.base import BaseLLM, LLMResponse, ModelResponse
from src._infrastructure.llm.domain.requests import LLMRequest, ModelRequest
from src._shared.tracing import traceable
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class ModelClient:
    """模型客户端 - 业务方调用的唯一入口

    职责：
    1. 重试机制：单次请求的退避重试
    2. 监控统计：调用耗时、成功率

    降级逻辑由 ModelBroker 内部管理，Client 不感知
    """

    def __init__(self, storage=None):
        self._storage = storage

    def _get_broker(self):
        """获取 broker 实例"""
        return get_model_broker(storage=self._storage)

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
                response = await self._get_broker().invoke(request)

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
        )

    async def stream(self, request: LLMRequest) -> AsyncIterator[str]:
        """流式对话接口（仅 LLM）"""
        model = request.model
        if not model:
            raise ValueError("LLMRequest.model 不能为空")

        try:
            # 流式暂不支持降级追踪，直接获取实例
            instance = await self._get_broker()._get_instance(model)
            if not isinstance(instance, BaseLLM):
                raise TypeError(f"Model {model} does not support streaming")
            async for chunk in instance.stream(request):
                yield chunk

            self._record_metrics(model, "stream", 0, True)
        except Exception as e:
            logger.error(f"Model {model} stream failed: {str(e)}")
            self._record_metrics(model, "stream", 0, False)
            raise

    def invalidate(self, model: str | None = None):
        """失效缓存"""
        self._get_broker().invalidate(model)

    @staticmethod
    def _record_metrics(model: str, method: str, duration: float, success: bool):
        """记录调用统计信息"""
        status = "success" if success else "failed"
        if duration > 0:
            logger.info(f"[Model Metrics] {model} | {method} | {status} | {duration:.3f}s")
        else:
            logger.info(f"[Model Metrics] {model} | {method} | {status}")


# 全局唯一无状态单例（将在启动时注入 storage）
model_client = None


def get_model_client(storage=None) -> ModelClient:
    """获取全局 ModelClient 实例"""
    global model_client
    if model_client is None:
        model_client = ModelClient(storage=storage)
    return model_client
