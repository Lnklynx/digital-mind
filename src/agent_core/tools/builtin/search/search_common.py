"""
Web 搜索工具共享组件

数据模型、缓存、内容处理、格式化函数。
"""

import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import httpx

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
    content: str = ""
    score: float = 0.0
    published_date: Optional[str] = None
    favicon: Optional[str] = None
    raw_content: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SearchResponse:
    """搜索响应"""
    query: str
    results: List[SearchResult]
    answer: Optional[str] = None
    images: List[Dict[str, str]] = field(default_factory=list)
    provider: str = ""
    response_time: float = 0.0
    cached: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


class SearchDepth(str, Enum):
    """搜索深度"""
    ULTRA_FAST = "ultra_fast"
    FAST = "fast"
    BASIC = "basic"
    ADVANCED = "advanced"


# ============================================================================
# 缓存
# ============================================================================

class SimpleCache:
    """简单的内存缓存"""

    def __init__(self, ttl: int = 3600):
        self.ttl = ttl
        self.cache: Dict[str, Tuple[SearchResponse, float]] = {}

    def _make_key(self, query: str, max_results: int, **kwargs) -> str:
        key_data = f"{query}:{max_results}:{sorted(kwargs.items())}"
        return hashlib.md5(key_data.encode()).hexdigest()

    def get(self, query: str, max_results: int, **kwargs) -> Optional[SearchResponse]:
        key = self._make_key(query, max_results, **kwargs)
        if key in self.cache:
            response, timestamp = self.cache[key]
            if time.time() - timestamp < self.ttl:
                response.cached = True
                logger.debug(f"[Cache] 命中缓存: {query}")
                return response
            del self.cache[key]
        return None

    def set(self, query: str, max_results: int, response: SearchResponse, **kwargs) -> None:
        key = self._make_key(query, max_results, **kwargs)
        self.cache[key] = (response, time.time())
        logger.debug(f"[Cache] 缓存结果: {query}")


# ============================================================================
# 内容处理
# ============================================================================

def deduplicate_results(results: List[SearchResult]) -> List[SearchResult]:
    """按 URL 去重"""
    seen: set[str] = set()
    return [r for r in results if r.url not in seen and not seen.add(r.url)]


def truncate_content(results: List[SearchResult], max_length: int = 500) -> List[SearchResult]:
    """截断内容"""
    for r in results:
        if len(r.snippet) > max_length:
            r.snippet = r.snippet[:max_length] + "..."
        if r.content and len(r.content) > max_length * 2:
            r.content = r.content[:max_length * 2] + "..."
    return results


# ============================================================================
# 格式化函数
# ============================================================================

def format_api_error(provider_name: str, error: Exception) -> str:
    """格式化 API 错误消息"""
    if isinstance(error, httpx.HTTPStatusError):
        return f"{provider_name} API 错误 ({error.response.status_code}): {error.response.text[:200]}"
    return f"{provider_name} 搜索失败: {str(error)}"


def format_unavailable_message(
        tool_name: str,
        env_var: str,
        alternatives: list[str],
) -> str:
    """格式化工具不可用消息"""
    lines = [
        f"{tool_name} 不可用: 未配置 API Key",
        "",
        f"请设置环境变量: export {env_var}='your-api-key'",
        "或使用其他搜索工具：",
    ]
    lines.extend(f"- {alt}" for alt in alternatives)
    return "\n".join(lines)


def format_search_error(error: Exception, alternatives: list[str]) -> str:
    """格式化搜索错误消息"""
    lines = [f"搜索失败: {str(error)}", ""]
    if alternatives:
        lines.append("提示: 可尝试其他搜索工具：")
        lines.extend(f"- {alt}" for alt in alternatives)
    return "\n".join(lines)


def format_result_header(
        emoji: str,
        title: str,
        count: int,
        response_time: float,
        cached: bool,
        *extra_parts: str,
) -> str:
    """格式化搜索结果标题行"""
    cache_tag = " [缓存]" if cached else ""
    parts = [f"{emoji} {title} ({count} 条)"]
    parts.extend(extra_parts)
    parts.append(f"耗时: {response_time:.2f}s{cache_tag}")
    return " - ".join(parts) + "\n"
