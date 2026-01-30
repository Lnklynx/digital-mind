"""摘要策略 - 领域服务

定义工具结果摘要的策略接口和实现。

注意：历史摘要功能已集成在 HistoryCompressionStrategy 中，
不需要单独的 HistorySummarizationStrategy。
"""
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.agent_core.context.domain.ports import LLMPort

logger = get_logger(__name__)

# 英文内容的字符数放大系数
# 配置中的 threshold/max_summary 是按中文字数设计的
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
        # 中文为主：1 token ≈ 1.5 字符
        return int(char_count / 1.5)
    else:
        # 英文为主：1 token ≈ 4 字符
        return int(char_count / 4)


class SummarizationStrategy(ABC):
    """摘要策略接口（领域服务）"""

    @abstractmethod
    async def summarize(
            self,
            content: str,
            tool_name: str | None = None,
    ) -> str:
        """生成摘要

        Args:
            content: 待摘要的内容
            tool_name: 工具名称（用于获取工具特定配置）

        Returns:
            摘要文本
        """
        pass


class ToolResultSummarizationStrategy(SummarizationStrategy):
    """工具结果摘要策略

    对工具返回的结果进行摘要，保留关键信息。
    根据工具特定配置动态调整摘要行为。

    配置说明（types.py 中的 TOOL_COMPRESSION_CONFIG）：
    - threshold: 触发摘要的阈值（中文字数）
    - max_summary: 摘要最大长度（中文字数）
    - prompt: 工具特定的摘要提示

    注意：配置值是按中文字数设计的，对于英文内容会自动调整。
    """

    def __init__(self, llm_port: "LLMPort"):
        """初始化工具结果摘要策略"""
        self._llm_port = llm_port

    async def summarize(
            self,
            content: str,
            tool_name: str | None = None,
    ) -> str:
        """生成工具结果摘要"""
        from src.agent_core.context.types import get_tool_compression_config

        # 获取工具特定配置（配置值是中文字数）
        config = get_tool_compression_config(tool_name or "")
        threshold_words = config.get("threshold", 2000)
        max_summary_words = config.get("max_summary", 800)
        custom_prompt = config.get("prompt", "提取关键信息，生成简洁摘要")

        # 根据内容语言调整阈值
        is_chinese = is_chinese_dominant(content)
        if is_chinese:
            # 中文：1字 ≈ 1字符
            threshold_chars = threshold_words
            max_summary_chars = max_summary_words
        else:
            # 英文：1单词 ≈ 5字符
            threshold_chars = threshold_words * ENGLISH_CHAR_MULTIPLIER
            max_summary_chars = max_summary_words * ENGLISH_CHAR_MULTIPLIER

        # 内容长度低于阈值，不进行摘要
        if len(content) <= threshold_chars:
            return content

        # 根据内容估算合适的 max_tokens
        estimated_tokens = estimate_tokens_from_chars(max_summary_chars, content)
        max_tokens = max(500, int(estimated_tokens * 1.5))

        logger.debug(
            f"工具摘要配置 | tool={tool_name}, is_chinese={is_chinese}, "
            f"threshold={threshold_chars}字符, max_summary={max_summary_chars}字符, "
            f"max_tokens={max_tokens}"
        )

        try:
            # prompt 中使用字数（对用户更直观）
            prompt = f"""请提取以下工具返回结果的关键信息，生成简洁摘要。

<tool_result>
{content}
</tool_result>

摘要要求：{custom_prompt}

额外要求：
1. 保留核心数据、关键结论和重要数值
2. 去除冗余格式和重复信息
3. 保持原文语言
4. 控制在 {max_summary_words} 字/词以内"""

            result = await self._llm_port.summarize(
                content=content,
                prompt=prompt,
                max_tokens=max_tokens,
            )

            # 确保摘要不超过最大字符数
            if len(result) > max_summary_chars:
                result = result[:max_summary_chars] + "..."

            return result

        except Exception as e:
            logger.warning(f"工具结果摘要失败: {e}")
            return content[:max_summary_chars] + "..."
