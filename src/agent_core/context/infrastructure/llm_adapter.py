"""LLM 适配器 - 基础设施层

实现领域层定义的 LLMPort 接口。
"""
from src._infrastructure.llm.application.client import model_client
from src.agent_core.context.domain.ports import LLMPort
from src._shared.domain import ChatMessage
from src._infrastructure.llm import LLMRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class LLMAdapter(LLMPort):
    """LLM 适配器实现

    通过 LLM 客户端实现摘要功能。
    """

    def __init__(self, model: str = "qwen-turbo"):
        """初始化 LLM 适配器

        Args:
            model: 使用的模型名称
        """
        self._model = model

    async def summarize(
            self,
            content: str,
            prompt: str,
            max_tokens: int = 500,
    ) -> str:
        """生成摘要

        Args:
            content: 待摘要的内容
            prompt: 摘要提示词
            max_tokens: 最大输出 token 数

        Returns:
            摘要文本
        """
        try:
            request = LLMRequest(
                model=self._model,
                messages=[ChatMessage.user(prompt)],
                temperature=0.3,
                max_tokens=max_tokens,
            )
            response = await model_client.chat(request)
            return response.content.strip()
        except Exception as e:
            logger.warning(f"LLM 摘要调用失败: {e}")
            raise

    async def summarize_history(
            self,
            history_text: str,
            prompt: str,
            max_tokens: int = 800,
    ) -> str:
        """生成历史摘要

        Args:
            history_text: 格式化的历史文本
            prompt: 摘要提示词
            max_tokens: 最大输出 token 数

        Returns:
            历史摘要文本
        """
        try:
            request = LLMRequest(
                model=self._model,
                messages=[ChatMessage.user(prompt)],
                temperature=0.3,
                max_tokens=max_tokens,
            )
            response = await model_client.chat(request)
            return response.content.strip()
        except Exception as e:
            logger.warning(f"LLM 历史摘要调用失败: {e}")
            raise
