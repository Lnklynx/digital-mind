import os
from abc import ABC, abstractmethod
from typing import List, Dict, Optional
from enum import Enum

import httpx

from ..core.tool import Tool
from ..context import ToolResult
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class SearchEngine(str, Enum):
    """支持的搜索引擎"""
    SEARXNG = "searxng"


class BaseSearchProvider(ABC):
    """搜索引擎基础接口"""

    def __init__(self, timeout: float = 3.0):
        self.timeout = timeout

    @abstractmethod
    async def search(self, query: str, num_results: int) -> List[Dict[str, str]]:
        """执行搜索，返回标准化结果"""
        pass


class SearXNGProvider(BaseSearchProvider):
    """SearXNG 公共实例实现"""

    # 多个稳定的公共实例作为备用
    DEFAULT_INSTANCES = [
        "https://searx.be",
        "https://search.bus-hit.me",
        "https://searx.tiekoetter.com",
        "https://search.sapti.me",
    ]

    def __init__(self, instance_url: Optional[str] = None, timeout: float = 3.0):
        super().__init__(timeout)
        custom_url = instance_url or os.getenv("SEARXNG_URL")
        if custom_url:
            self.instances = [custom_url]
        else:
            self.instances = self.DEFAULT_INSTANCES

    async def search(self, query: str, num_results: int) -> List[Dict[str, str]]:
        """尝试多个实例直到成功"""
        last_error = None

        for instance_url in self.instances:
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.get(
                        f"{instance_url}/search",
                        params={
                            "q": query,
                            "format": "json",
                            "language": "all",
                            "safesearch": 0
                        }
                    )
                    response.raise_for_status()
                    data = response.json()

                    results = []
                    for item in data.get("results", [])[:num_results]:
                        results.append({
                            "title": item.get("title", ""),
                            "url": item.get("url", ""),
                            "snippet": item.get("content", ""),
                        })

                    if results:
                        logger.info(f"[SearXNG] 使用实例 {instance_url} 搜索成功")
                        return results

            except Exception as e:
                last_error = e
                logger.info(f"[SearXNG] 实例 {instance_url} 失败: {str(e)}")
                continue

        # 所有实例都失败
        raise Exception(f"所有 SearXNG 实例均不可用: {str(last_error)}")


class WebSearchTool(Tool):
    """Web search tool - using SearXNG"""

    name = "web_search"
    description = """Search the internet for real-time information using SearXNG search engine.

Use cases:
- Query latest news and current events
- Get real-time data and statistics
- Search technical documentation and tutorials
- Find product information and reviews
- Get information not available in the knowledge base

Features:
- Aggregates results from multiple search engines
- Privacy-focused, no tracking
- Supports multilingual search"""

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keywords or question. Use specific, clear keywords for better results. Example: 'Python asyncio tutorial' or '2024 AI development trends'"
            },
            "num_results": {
                "type": "integer",
                "description": "Number of search results to return. Default 5, maximum 10. Recommended: 3-5 for quick queries, 8-10 for in-depth research",
                "default": 5,
                "minimum": 1,
                "maximum": 10
            }
        },
        "required": ["query"]
    }

    def __init__(self):
        self.provider = SearXNGProvider(timeout=3.0)

    async def execute(
            self,
            query: str = "",
            num_results: int = 5,
            **kwargs
    ) -> ToolResult:
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        num_results = min(max(1, num_results), 10)
        logger.info(f"[WebSearchTool] 开始搜索: query='{query}'")

        try:
            results = await self.provider.search(query, num_results)
            return ToolResult(output=self._format_results(results, query))
        except Exception as e:
            logger.warning(f"[WebSearchTool] 搜索失败: {str(e)}")
            return ToolResult(
                output=(
                    f"搜索失败: {str(e)}\n\n"
                    f"请检查网络连接是否正常，或 SearXNG 公共实例是否可用"
                )
            )

    def _format_results(self, results: List[Dict[str, str]], query: str) -> str:
        """格式化搜索结果"""
        if not results:
            return f"未找到与 '{query}' 相关的结果"

        output_lines = [f"搜索结果 ({len(results)} 条):\n"]
        for i, r in enumerate(results, 1):
            output_lines.append(f"{i}. {r['title']}")
            output_lines.append(f"   URL: {r['url']}")
            if r['snippet']:
                output_lines.append(f"   摘要: {r['snippet']}\n")

        return "\n".join(output_lines)
