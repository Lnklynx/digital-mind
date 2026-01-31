"""Model Broker - 资源管理 + 健康追踪 + 自动降级"""
import inspect
import asyncio
from typing import Dict, Type
from collections import defaultdict

from src._infrastructure.llm.domain.base import BaseLLM, BaseProvider, BaseVision, BaseImageGen, ModelResponse
from src._infrastructure.llm.domain.entities import LLMConfig, ModelCategory
from src._infrastructure.llm.domain.requests import LLMRequest, ModelRequest
from src._infrastructure.llm.infrastructure.persistence.llm_config_repo import (
    LLMConfigRepo,
)
from src._infrastructure.llm.infrastructure.provider.ollama_provider import OllamaLLM
from src._infrastructure.llm.infrastructure.provider.openai_provider import OpenAILLM
from src._infrastructure.llm.infrastructure.provider.anthropic_provider import AnthropicLLM
from src._infrastructure.llm.infrastructure.provider.gemini_provider import GeminiLLM
from src._infrastructure.llm.infrastructure.provider.qwen_asr import QwenASR
from src._infrastructure.llm.infrastructure.provider.qwen_provider import QwenLLM
from src._infrastructure.llm.infrastructure.provider.qwen_vision import QwenVision
from src._infrastructure.llm.infrastructure.provider.openai_vision import OpenAIVision
from src._infrastructure.llm.infrastructure.provider.wanx_provider import WanxImageGen
from src._infrastructure.llm.infrastructure.provider.dalle_provider import DallEImageGen
from src._infrastructure.database import async_session
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class ModelBroker:
    """Model Broker

    职责：
    1. 管理模型实例生命周期
    2. 追踪各渠道健康状态
    3. 自动降级切换
    """

    _providers: Dict[str, Type[BaseLLM]] = {
        "qwen": QwenLLM,
        "openai": OpenAILLM,
        "ollama": OllamaLLM,
        "gemini": GeminiLLM,
        "anthropic": AnthropicLLM,
    }

    _audio_providers: Dict[str, Type[BaseProvider]] = {
        "qwen": QwenASR,
    }

    _vision_providers: Dict[str, Type[BaseVision]] = {
        "qwen": QwenVision,
        "openai": OpenAIVision,
    }

    _imagegen_providers: Dict[str, Type[BaseImageGen]] = {
        "qwen": WanxImageGen,
        "openai": DallEImageGen,
    }

    FAIL_THRESHOLD = 3  # 连续失败N次触发降级

    def __init__(self):
        self._lock = asyncio.Lock()
        # model -> 当前使用的实例
        self._instances: Dict[str, BaseProvider] = {}
        # model -> 所有可用配置列表（按优先级排序）
        self._configs: Dict[str, list[LLMConfig]] = {}
        # model -> 当前使用的配置索引
        self._current_idx: Dict[str, int] = defaultdict(int)
        # model -> 当前渠道连续失败次数
        self._fail_counts: Dict[str, int] = defaultdict(int)

    async def invoke(self, request: ModelRequest) -> ModelResponse:
        """统一调用接口"""
        model = request.model
        instance = await self._get_instance(model)

        # 记录请求
        if isinstance(request, LLMRequest):
            logger.info(f"[Model Request] model={model}, messages_count={len(request.messages)}, "
                        f"temperature={request.temperature}, max_tokens={request.max_tokens}")
            logger.info(f"[Model Request Detail] model={model}, messages={request.messages}")

        try:
            result = await instance.invoke(request)
            self._mark_success(model)

            # 记录响应
            logger.info(f"[Model Response] model={model}, text_length={len(result.content or '')}, "
                        f"has_tool_calls={bool(result.tool_calls)}, usage={result.usage}")

            return result
        except Exception as e:
            self._mark_failed(model)
            logger.error(f"[Model Error] model={model}, error={str(e)}")
            raise

    async def _get_instance(self, model: str) -> BaseProvider:
        """获取当前最优实例"""
        if model in self._instances:
            return self._instances[model]

        async with self._lock:
            if model in self._instances:
                return self._instances[model]

            # 加载配置并创建实例
            configs = await self._load_configs(model)
            if not configs:
                raise ValueError(f"未找到模型配置: {model}")

            idx = self._current_idx[model]
            if idx >= len(configs):
                # 所有渠道都试过了，重置到第一个
                idx = 0
                self._current_idx[model] = 0
                self._fail_counts[model] = 0

            instance = self._create_instance(configs[idx])
            self._instances[model] = instance
            return instance

    async def _load_configs(self, model: str) -> list[LLMConfig]:
        """加载模型的所有可用配置（按 is_default DESC 排序）"""
        if model in self._configs:
            return self._configs[model]

        async with async_session() as db:
            repo = LLMConfigRepo(db)
            configs = await repo.list_by_model(model)

        self._configs[model] = configs
        return configs

    def _create_instance(self, config: LLMConfig) -> BaseProvider:
        """根据配置创建实例"""
        provider_name = config.provider.lower().strip()
        category = config.category

        # 根据 category 选择 provider 类
        if category == ModelCategory.AUDIO:
            cls = self._audio_providers.get(provider_name)
        elif category == ModelCategory.VISION:
            cls = self._vision_providers.get(provider_name)
        elif category == ModelCategory.MULTIMODAL:
            # 多模态模型优先使用视觉 provider
            cls = self._vision_providers.get(provider_name)
            if not cls:
                cls = self._providers.get(provider_name)
        elif category == ModelCategory.IMAGEGEN:
            cls = self._imagegen_providers.get(provider_name)
        else:
            cls = self._providers.get(provider_name)

        if not cls:
            raise ValueError(f"不支持的 Provider: {provider_name} (category={category})")

        # 动态匹配构造参数
        init_params = inspect.signature(cls.__init__).parameters
        valid_keys = set(init_params.keys()) - {"self"}

        # 从 config.config 中提取缓存配置（如果存在）
        cache_config = None
        if config.config:
            cache_config = config.config.get("cache_config")

        all_params = {
            "model": config.model,
            "api_key": config.api_key,
            "base_url": config.base_url,
            "cache_config": cache_config,
            **(config.config or {})
        }

        kwargs = {k: v for k, v in all_params.items() if k in valid_keys and v is not None}

        return cls(**kwargs)  # type: ignore[call-arg]

    def _mark_success(self, model: str):
        """标记成功，重置失败计数"""
        self._fail_counts[model] = 0

    def _mark_failed(self, model: str):
        """标记失败，累计达阈值则切换渠道"""
        self._fail_counts[model] += 1
        if self._fail_counts[model] >= self.FAIL_THRESHOLD:
            self._switch_channel(model)

    def _switch_channel(self, model: str):
        """切换到下一个渠道"""
        self._current_idx[model] += 1
        self._instances.pop(model, None)
        self._fail_counts[model] = 0

    def invalidate(self, model: str | None = None):
        """失效缓存（配置变更时调用）"""
        if model:
            self._instances.pop(model, None)
            self._configs.pop(model, None)
            self._current_idx.pop(model, None)
            self._fail_counts.pop(model, None)
        else:
            self._instances.clear()
            self._configs.clear()
            self._current_idx.clear()
            self._fail_counts.clear()


# 全局单例
model_broker = ModelBroker()
