"""压缩策略抽象基类"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from src.llm.domain.messages import ChatMessage


@dataclass
class CompressionResult:
    """压缩结果
    
    Attributes:
        messages: 压缩后的消息列表
        compressed_ids: 被压缩的原始消息数据库 ID 列表
        summary_content: 生成的摘要内容（如果有压缩发生）
        did_compress: 是否实际执行了压缩
        context_exhausted: 上下文已满且无法继续压缩，需要用户创建新任务
    """
    messages: list[ChatMessage]
    compressed_ids: list[int] = field(default_factory=list)
    summary_content: str | None = None
    did_compress: bool = False
    context_exhausted: bool = False


class HistoryCompressor(ABC):
    @abstractmethod
    async def compress(
        self,
        messages: list[ChatMessage],
        current_query: str = "",
        max_tokens: int = 0,
        conversation_uid: str | None = None,
        task_id: str | None = None,
    ) -> CompressionResult:
        """压缩历史消息
        
        Args:
            messages: 原始消息列表
            current_query: 当前用户查询（用于相关性判断）
            max_tokens: token 预算
            conversation_uid: 会话 UID
            task_id: 任务 ID
            
        Returns:
            CompressionResult 包含压缩后的消息和被压缩的消息 ID
        """
        pass
