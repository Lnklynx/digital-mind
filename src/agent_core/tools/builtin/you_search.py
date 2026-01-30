"""
You.com Search Tool - 统一的 Web 和 News 搜索工具

提供 LLM 优化的搜索结果，支持实时爬取完整内容。
"""

import time
from typing import Optional

import httpx

from src._infrastructure.config import get_settings
from .search_common import (
    BaseSearchProvider,
    SearchResult,
    SearchResponse,
    SimpleCache,
    logger,
)
from ..context import ToolResult
from ..core.tool import Tool


class YouProvider(BaseSearchProvider):
    """You.com 搜索引擎实现 - 统一的 Web 和 News 搜索"""

    API_URL = "https://ydc-index.io/v1/search"

    def __init__(self, timeout: float = 10.0):
        super().__init__(name="you", priority=0, timeout=timeout)
        self.api_key = get_settings().you_api_key
        if not self.api_key:
            logger.warning("[You.com] 未配置 API Key，provider 不可用")

    def is_available(self) -> bool:
        return (
                self.api_key is not None
                and self.health.status.value != "unavailable"
        )

    async def search(
            self,
            query: str,
            max_results: int = 10,
            **kwargs
    ) -> SearchResponse:
        if not self.is_available():
            raise Exception("You.com provider 不可用：缺少 API Key")

        start_time = time.time()

        # 构建请求参数
        params = {
            "query": query,
            "count": min(max_results, 20),  # 每个部分的最大结果数
        }

        # 可选参数
        if "freshness" in kwargs:
            params["freshness"] = kwargs["freshness"]

        if "offset" in kwargs:
            params["offset"] = min(max(0, kwargs["offset"]), 9)

        if "country" in kwargs:
            params["country"] = kwargs["country"]

        if "language" in kwargs:
            params["language"] = kwargs["language"]

        if "safesearch" in kwargs:
            params["safesearch"] = kwargs["safesearch"]

        # Livecrawl 选项
        if kwargs.get("livecrawl"):
            params["livecrawl"] = kwargs["livecrawl"]  # web, news, or all
            if "livecrawl_formats" in kwargs:
                params["livecrawl_formats"] = kwargs["livecrawl_formats"]  # html or markdown

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    self.API_URL,
                    params=params,
                    headers={
                        "X-API-Key": self.api_key,
                    }
                )
                response.raise_for_status()
                data = response.json()

                # 解析结果
                results = []

                # 处理 web 结果
                web_results = data.get("results", {}).get("web", [])
                for item in web_results:
                    # 提取 snippets
                    snippets = item.get("snippets", [])
                    snippet_text = " ".join(snippets) if snippets else item.get("description", "")

                    # 提取 contents（如果有 livecrawl）
                    contents = item.get("contents", {})
                    full_content = contents.get("markdown", "") or contents.get("html", "")

                    result = SearchResult(
                        title=item.get("title", ""),
                        url=item.get("url", ""),
                        snippet=snippet_text[:500] if snippet_text else "",
                        content=full_content,
                        published_date=item.get("page_age"),
                        favicon=item.get("favicon_url"),
                        metadata={
                            "type": "web",
                            "snippets": snippets,
                            "thumbnail_url": item.get("thumbnail_url"),
                            "authors": item.get("authors", []),
                        }
                    )
                    results.append(result)

                # 处理 news 结果
                news_results = data.get("results", {}).get("news", [])
                for item in news_results:
                    # 提取 contents（如果有 livecrawl）
                    contents = item.get("contents", {})
                    full_content = contents.get("markdown", "") or contents.get("html", "")

                    result = SearchResult(
                        title=item.get("title", ""),
                        url=item.get("url", ""),
                        snippet=item.get("description", "")[:500],
                        content=full_content,
                        published_date=item.get("page_age"),
                        metadata={
                            "type": "news",
                            "thumbnail_url": item.get("thumbnail_url"),
                        }
                    )
                    results.append(result)

                response_time = time.time() - start_time
                self.record_success(response_time)

                # 提取元数据
                metadata = data.get("metadata", {})

                return SearchResponse(
                    query=query,
                    results=results,
                    provider=self.name,
                    response_time=response_time,
                    metadata={
                        "search_uuid": metadata.get("search_uuid"),
                        "latency": metadata.get("latency"),
                        "web_count": len(web_results),
                        "news_count": len(news_results),
                    }
                )

        except httpx.HTTPStatusError as e:
            self.record_failure()
            raise Exception(self.format_api_error(e))
        except Exception as e:
            self.record_failure()
            raise Exception(f"You.com 搜索失败: {str(e)}")


# ============================================================================
# You.com Search Tool
# ============================================================================

class YouSearchTool(Tool):
    """You.com Search Tool - 统一的 Web 和 News 搜索工具

    提供 LLM 优化的搜索结果，自动返回 web 和 news 结果，支持实时爬取完整内容。
    """

    name = "search_you"
    description = """Search the internet using You.com's unified search API and get LLM-ready results from both web and news sources.

This tool automatically returns both web pages and news articles relevant to your query, with query-relevant text snippets.

Use cases:
- Get comprehensive results from both web and news sources in one call
- Search for current events and news with web context
- Get LLM-ready snippets highlighting relevant passages
- Optionally livecrawl pages for full content

Features:
- Unified web + news results
- Query-relevant snippets (text excerpts highlighting relevant passages)
- Real-time livecrawling for full page content (HTML or Markdown)
- Freshness filtering (day, week, month, year, or date range)
- Country and language filtering
- Content moderation (safesearch)

DO NOT use this tool for:
- Getting AI-generated answers (use search_tavily instead)
- Academic research with categories (use search_exa instead)
- Simple link lists without snippets (use search_web instead)

This tool uses You.com API which requires an API key."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query. Can include search operators to refine results."
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results to return per section (web and news). Default 10, maximum 20.",
                "default": 10,
                "minimum": 1,
                "maximum": 20
            },
            "freshness": {
                "type": "string",
                "description": "Filter by freshness: 'day', 'week', 'month', 'year', or date range 'YYYY-MM-DDtoYYYY-MM-DD'",
                "enum": ["day", "week", "month", "year"]
            },
            "livecrawl": {
                "type": "string",
                "description": "Enable livecrawling to get full page content: 'web', 'news', or 'all'",
                "enum": ["web", "news", "all"]
            },
            "livecrawl_format": {
                "type": "string",
                "description": "Format of livecrawled content: 'html' or 'markdown'. Default 'markdown'.",
                "enum": ["html", "markdown"],
                "default": "markdown"
            },
            "country": {
                "type": "string",
                "description": "Country code for geographical focus (e.g., 'US', 'GB', 'CN')"
            },
            "language": {
                "type": "string",
                "description": "Language code (BCP 47 format, e.g., 'EN', 'ZH-HANS')"
            },
            "use_cache": {
                "type": "boolean",
                "description": "Use cached results if available. Default True.",
                "default": True
            }
        },
        "required": ["query"]
    }

    def __init__(self):
        self.provider = YouProvider()
        self.cache = SimpleCache(ttl=3600)  # 1 小时缓存

    def _format_unavailable_message(self) -> str:
        """格式化不可用消息"""
        return (
            "You.com 搜索不可用: 未配置 YOU_API_KEY\n\n"
            "请设置环境变量: export YOU_API_KEY='your-api-key'\n"
            "或使用其他搜索工具：\n"
            "- search_web: 免费的传统搜索\n"
            "- search_tavily: AI 答案搜索\n"
            "- search_exa: 神经搜索"
        )

    def _format_error_message(self, error: Exception) -> str:
        """格式化错误消息"""
        return (
            f"搜索失败: {str(error)}\n\n"
            f"提示: 如果 You.com 不可用，可以使用其他搜索工具：\n"
            f"- search_web: 免费的传统搜索\n"
            f"- search_tavily: AI 答案搜索\n"
            f"- search_exa: 神经搜索"
        )

    async def execute(
            self,
            query: str = "",
            max_results: int = 10,
            freshness: Optional[str] = None,
            livecrawl: Optional[str] = None,
            livecrawl_format: str = "markdown",
            country: Optional[str] = None,
            language: Optional[str] = None,
            use_cache: bool = True,
            **kwargs
    ) -> ToolResult:
        # 1. 参数验证
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        # 2. 可用性检查
        if not self.provider.is_available():
            return ToolResult(output=self._format_unavailable_message())

        # 3. 参数验证
        max_results = min(max(1, max_results), 20)

        logger.info(f"[YouSearchTool] 开始搜索: query='{query}'")

        # 构建参数
        search_params = {
            "freshness": freshness,
            "livecrawl": livecrawl,
            "livecrawl_formats": livecrawl_format,
            "country": country,
            "language": language,
        }
        # 移除 None 值
        search_params = {k: v for k, v in search_params.items() if v is not None}

        # 4. 缓存检查
        if use_cache:
            cached = self.cache.get(query, max_results, **search_params)
            if cached:
                logger.info(f"[YouSearchTool] 使用缓存结果")
                return ToolResult(output=self._format_response(cached))

        # 5. 执行搜索
        try:
            response = await self.provider.search(
                query=query,
                max_results=max_results,
                **search_params,
                **kwargs
            )

            # 缓存结果
            if use_cache:
                self.cache.set(query, max_results, response, **search_params)

            return ToolResult(output=self._format_response(response))

        except Exception as e:
            logger.error(f"[YouSearchTool] 搜索失败: {str(e)}")
            return ToolResult(output=self._format_error_message(e))

    def _format_response(self, response: SearchResponse) -> str:
        """格式化搜索响应"""
        lines = []

        # 标题
        cache_tag = " [缓存]" if response.cached else ""
        web_count = response.metadata.get("web_count", 0)
        news_count = response.metadata.get("news_count", 0)

        lines.append(
            f"🔍 You.com 搜索结果 - "
            f"Web: {web_count} 条, News: {news_count} 条 - "
            f"耗时: {response.response_time:.2f}s{cache_tag}\n"
        )

        if not response.results:
            lines.append(f"未找到与 '{response.query}' 相关的结果")
            return "\n".join(lines)

        # 分组显示 web 和 news 结果
        web_results = [r for r in response.results if r.metadata.get("type") == "web"]
        news_results = [r for r in response.results if r.metadata.get("type") == "news"]

        # Web 结果
        if web_results:
            lines.append("📄 Web 结果:\n")
            for i, result in enumerate(web_results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")

                # Snippets（关键特性）
                if result.metadata.get("snippets"):
                    snippets = result.metadata["snippets"]
                    if snippets:
                        lines.append(f"   关键片段:")
                        for j, snippet in enumerate(snippets[:2], 1):
                            lines.append(f"     • {snippet}")

                # 完整内容（如果有 livecrawl）
                if result.content:
                    content_preview = result.content[:200]
                    if len(result.content) > 200:
                        content_preview += "..."
                    lines.append(f"   完整内容: {content_preview}")

                # 作者
                if result.metadata.get("authors"):
                    authors = result.metadata["authors"]
                    if authors:
                        lines.append(f"   作者: {', '.join(authors[:3])}")

                lines.append("")

        # News 结果
        if news_results:
            lines.append("📰 News 结果:\n")
            for i, result in enumerate(news_results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")

                if result.published_date:
                    lines.append(f"   发布时间: {result.published_date}")

                if result.snippet:
                    lines.append(f"   摘要: {result.snippet}")

                # 完整内容（如果有 livecrawl）
                if result.content:
                    content_preview = result.content[:200]
                    if len(result.content) > 200:
                        content_preview += "..."
                    lines.append(f"   完整内容: {content_preview}")

                lines.append("")

        # 元数据
        if response.metadata.get("search_uuid"):
            lines.append(f"Search UUID: {response.metadata['search_uuid']}")

        return "\n".join(lines)
