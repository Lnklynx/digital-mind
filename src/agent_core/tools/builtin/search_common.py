"""
搜索工具共享基础设施

包含数据模型、缓存、内容处理器等共享组件
"""

import hashlib
import time
from abc import ABC, abstractmethod
from typing import List, Dict, Optional, Any, Tuple
from enum import Enum
from dataclasses import dataclass, field

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


# ============================================================================
# 数据模型
# ============================================================================

@dataclass
class SearchResult:
    """标准化的搜索结果"""
    title: str
    url: str
    snippet: str = ""
    content: str = ""  # 完整内容（如果可用）
    score: float = 0.0
    published_date: Optional[str] = None
    favicon: Optional[str] = None
    raw_content: Optional[str] = None  # 原始 HTML/Markdown
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchResponse:
    """搜索响应"""
    query: str
    results: List[SearchResult]
    answer: Optional[str] = None  # LLM 生成的答案
    images: List[Dict[str, str]] = field(default_factory=list)
    provider: str = ""  # 使用的 provider 名称
    response_time: float = 0.0
    cached: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


class SearchDepth(str, Enum):
    """搜索深度"""
    ULTRA_FAST = "ultra_fast"
    FAST = "fast"
    BASIC = "basic"
    ADVANCED = "advanced"


class ProviderStatus(str, Enum):
    """Provider 状态"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


@dataclass
class ProviderHealth:
    """Provider 健康状态"""
    status: ProviderStatus = ProviderStatus.HEALTHY
    success_count: int = 0
    failure_count: int = 0
    last_success: Optional[float] = None
    last_failure: Optional[float] = None
    avg_response_time: float = 0.0

    @property
    def success_rate(self) -> float:
        total = self.success_count + self.failure_count
        return self.success_count / total if total > 0 else 0.0


# ============================================================================
# 缓存层
# ============================================================================

class SimpleCache:
    """简单的内存缓存"""

    def __init__(self, ttl: int = 3600):
        self.ttl = ttl  # 缓存过期时间（秒）
        self.cache: Dict[str, Tuple[SearchResponse, float]] = {}

    def _make_key(self, query: str, max_results: int, **kwargs) -> str:
        """生成缓存键"""
        key_data = f"{query}:{max_results}:{sorted(kwargs.items())}"
        return hashlib.md5(key_data.encode()).hexdigest()

    def get(self, query: str, max_results: int, **kwargs) -> Optional[SearchResponse]:
        """获取缓存"""
        key = self._make_key(query, max_results, **kwargs)
        if key in self.cache:
            response, timestamp = self.cache[key]
            if time.time() - timestamp < self.ttl:
                response.cached = True
                logger.debug(f"[Cache] 命中缓存: {query}")
                return response
            else:
                # 过期，删除
                del self.cache[key]
        return None

    def set(self, query: str, max_results: int, response: SearchResponse, **kwargs):
        """设置缓存"""
        key = self._make_key(query, max_results, **kwargs)
        self.cache[key] = (response, time.time())
        logger.debug(f"[Cache] 缓存结果: {query}")

    def clear(self):
        """清空缓存"""
        self.cache.clear()


# ============================================================================
# 内容处理器
# ============================================================================

class ContentProcessor:
    """搜索结果内容处理器"""

    @staticmethod
    def deduplicate_results(results: List[SearchResult]) -> List[SearchResult]:
        """去重：基于 URL"""
        seen_urls = set()
        unique_results = []
        for result in results:
            if result.url not in seen_urls:
                seen_urls.add(result.url)
                unique_results.append(result)
        return unique_results

    @staticmethod
    def truncate_content(results: List[SearchResult], max_length: int = 500) -> List[SearchResult]:
        """截断内容"""
        for result in results:
            if len(result.snippet) > max_length:
                result.snippet = result.snippet[:max_length] + "..."
            if result.content and len(result.content) > max_length * 2:
                result.content = result.content[:max_length * 2] + "..."
        return results

    @staticmethod
    def filter_by_score(results: List[SearchResult], min_score: float = 0.5) -> List[SearchResult]:
        """按分数过滤"""
        return [r for r in results if r.score >= min_score]


# ============================================================================
# Provider 基类
# ============================================================================

class BaseSearchProvider(ABC):
    """搜索引擎 Provider 基类"""

    def __init__(self, name: str, priority: int = 0, timeout: float = 5.0):
        self.name = name
        self.priority = priority  # 优先级，数字越小优先级越高
        self.timeout = timeout
        self.health = ProviderHealth()

    @abstractmethod
    async def search(
        self,
        query: str,
        max_results: int = 5,
        **kwargs
    ) -> SearchResponse:
        """执行搜索"""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """检查 provider 是否可用"""
        pass

    def record_success(self, response_time: float):
        """记录成功"""
        self.health.success_count += 1
        self.health.last_success = time.time()
        # 更新平均响应时间
        total = self.health.success_count + self.health.failure_count
        self.health.avg_response_time = (
            (self.health.avg_response_time * (total - 1) + response_time) / total
        )
        # 更新状态
        if self.health.success_rate > 0.8:
            self.health.status = ProviderStatus.HEALTHY
        elif self.health.success_rate > 0.5:
            self.health.status = ProviderStatus.DEGRADED

    def record_failure(self):
        """记录失败"""
        self.health.failure_count += 1
        self.health.last_failure = time.time()
        # 更新状态
        if self.health.success_rate < 0.2:
            self.health.status = ProviderStatus.UNAVAILABLE
        elif self.health.success_rate < 0.5:
            self.health.status = ProviderStatus.DEGRADED

    def validate_max_results(self, max_results: int, max_allowed: int) -> int:
        """统一的结果数量验证

        Args:
            max_results: 请求的结果数量
            max_allowed: 允许的最大结果数量

        Returns:
            验证后的结果数量（在 1 到 max_allowed 之间）
        """
        return min(max(1, max_results), max_allowed)

    def format_api_error(self, error: Exception) -> str:
        """统一的错误消息格式

        Args:
            error: 异常对象

        Returns:
            格式化的错误消息
        """
        import httpx
        if isinstance(error, httpx.HTTPStatusError):
            return f"{self.name} API 错误 ({error.response.status_code}): {error.response.text[:200]}"
        return f"{self.name} 搜索失败: {str(error)}"
