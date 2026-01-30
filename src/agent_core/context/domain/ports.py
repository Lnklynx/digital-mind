"""领域层端口定义

定义领域层与基础设施层的交互接口。
"""
from abc import ABC, abstractmethod


class LLMPort(ABC):
    """LLM 调用端口

    领域层通过此端口与 LLM 服务交互，
    具体实现由基础设施层提供。
    """

    @abstractmethod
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
        pass

    @abstractmethod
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
        pass
