"""工具结果压缩策略 - 领域服务

对工具返回结果进行压缩，尽量无损地减少内容体积。
"""
from abc import ABC, abstractmethod

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

# 英文内容的字符数放大系数
# 配置中的 threshold/max_output 是按中文字数设计的
# 英文 1 个单词 ≈ 5-6 个字符，所以英文内容需要放大阈值
ENGLISH_CHAR_MULTIPLIER = 5


def is_chinese_dominant(content: str, sample_size: int = 500) -> bool:
    """判断内容是否以中文为主

    Args:
        content: 内容文本
        sample_size: 采样大小

    Returns:
        True 如果中文字符占比超过 30%
    """
    if not content:
        return False

    sample = content[:sample_size]
    chinese_chars = sum(1 for c in sample if '\u4e00' <= c <= '\u9fff')
    chinese_ratio = chinese_chars / len(sample)

    return chinese_ratio > 0.3


def estimate_tokens_from_chars(char_count: int, content: str = "") -> int:
    """估算字符数对应的 token 数

    中英文的字符数和 token 数差异很大：
    - 英文：1 token ≈ 4 字符
    - 中文：1 token ≈ 1.5 字符（保守估计）

    Args:
        char_count: 目标字符数
        content: 可选的内容样本，用于判断语言类型

    Returns:
        估算的 token 数
    """
    if is_chinese_dominant(content):
        return int(char_count / 1.5)
    else:
        return int(char_count / 4)


class CompressionStrategy(ABC):
    """压缩策略接口（领域服务）"""

    @abstractmethod
    async def compress(
            self,
            content: str,
            tool_name: str | None = None,
            model: str | None = None,
    ) -> str:
        """压缩内容

        Args:
            content: 待压缩的内容
            tool_name: 工具名称（用于获取工具特定配置）
            model: 使用的模型（可选）

        Returns:
            压缩后的文本
        """
        pass


class ToolResultCompressionStrategy(CompressionStrategy):
    """工具结果压缩策略

    对工具返回的结果进行压缩，尽量保留完整信息。
    根据工具特定配置动态调整压缩行为。

    配置说明（types.py 中的 TOOL_COMPRESSION_CONFIG）：
    - threshold: 触发压缩的阈值（中文字数）
    - max_output: 压缩后最大长度（中文字数）
    - prompt: 工具特定的压缩提示

    注意：配置值是按中文字数设计的，对于英文内容会自动调整。
    """

    DEFAULT_MODEL = "qwen3.5-plus"

    def __init__(self, default_model: str | None = None):
        """初始化工具结果压缩策略

        Args:
            default_model: 默认使用的模型，不传则使用 DEFAULT_MODEL
        """
        self._default_model = default_model or self.DEFAULT_MODEL

    async def compress(
            self,
            content: str,
            tool_name: str | None = None,
            model: str | None = None,
    ) -> str:
        """压缩工具结果

        Args:
            content: 待压缩的内容
            tool_name: 工具名称（用于获取工具特定配置）
            model: 使用的模型，不传则使用默认模型
        """
        from src._infrastructure.llm import LLMRequest
        from src._infrastructure.llm.application.client import model_client
        from src._shared.domain import ChatMessage
        from src.agent_core.context.types import get_tool_compression_config

        effective_model = model or self._default_model

        # 获取工具特定配置（配置值是中文字数）
        config = get_tool_compression_config(tool_name or "")
        threshold_words = config.get("threshold", 2000)
        max_output_words = config.get("max_output", 800)
        custom_prompt = config.get("prompt", "保留关键信息，尽量无损压缩")

        # 根据内容语言调整阈值
        is_chinese = is_chinese_dominant(content)
        if is_chinese:
            threshold_chars = threshold_words
            max_output_chars = max_output_words
        else:
            threshold_chars = threshold_words * ENGLISH_CHAR_MULTIPLIER
            max_output_chars = max_output_words * ENGLISH_CHAR_MULTIPLIER

        # 内容长度低于阈值，不进行压缩
        if len(content) <= threshold_chars:
            return content

        # 根据内容估算合适的 max_tokens
        estimated_tokens = estimate_tokens_from_chars(max_output_chars, content)
        max_tokens = max(500, int(estimated_tokens * 1.5))

        logger.debug(
            f"工具压缩配置 | tool={tool_name}, model={effective_model}, "
            f"is_chinese={is_chinese}, threshold={threshold_chars}字符, "
            f"max_output={max_output_chars}字符, max_tokens={max_tokens}"
        )

        try:
            prompt = f"""请压缩以下工具返回结果，尽量保留完整信息。

<tool_result>
{content}
</tool_result>

压缩要求：{custom_prompt}

额外要求：
1. 保留所有核心数据、关键结论和重要数值
2. 去除冗余格式和重复信息
3. 保持原文语言
4. 控制在 {max_output_words} 字/词以内"""

            request = LLMRequest(
                model=effective_model,
                messages=[ChatMessage.user(prompt)],
                temperature=0.3,
                max_tokens=2000,
            )
            response = await model_client.chat(request)
            result = response.content.strip()

            if len(result) > max_output_chars:
                result = result[:max_output_chars] + "..."

            return result

        except Exception as e:
            logger.warning(f"工具结果压缩失败: {e}")
            return content[:max_output_chars] + "..."
