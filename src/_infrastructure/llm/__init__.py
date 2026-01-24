"""LLM 模块 - 统一的模型调用接口

该模块采用关注点分离架构：
1. ModelClient: 无状态门面，负责业务逻辑增强（重试、统计、兼容性）。
2. ModelBroker: 有状态资源池，负责实例生命周期管理与配置自动加载。
3. BaseProvider/BaseLLM/BaseASR: 统一的适配器接口。

Usage:
    from src._infrastructure.llm import get_model_client, LLMRequest, ASRRequest, ChatMessage

    # 获取客户端实例（首次调用时可传入 storage）
    model_client = get_model_client(storage=storage_instance)

    # LLM 对话
    response = await model_client.invoke(LLMRequest(model="qwen-turbo", messages=[ChatMessage.user("你好")]))

    # LLM 流式对话
    async for chunk in model_client.stream(LLMRequest(model="gpt-4o", messages=[ChatMessage.user("讲个故事")])):
        print(chunk, end="")

    # 语音识别
    response = await model_client.invoke(ASRRequest(model="paraformer-8k-v2", audio_data=audio_bytes))
"""

from .application.client import get_model_client, ModelClient
from .domain.base import BaseProvider, BaseLLM, BaseASR, LLMResponse, ModelResponse
from .domain.requests import LLMRequest, ASRRequest, VisionRequest, ModelRequest
from .domain.messages import ChatMessage, ToolCall

__all__ = [
    "get_model_client",
    "ModelClient",
    "BaseProvider",
    "BaseLLM",
    "BaseASR",
    "LLMRequest",
    "ASRRequest",
    "VisionRequest",
    "ModelRequest",
    "LLMResponse",
    "ModelResponse",
    "ChatMessage",
    "ToolCall",
]

