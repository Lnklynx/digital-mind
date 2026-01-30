"""
Tavily Search Tool - 专为 LLM Agent 优化的搜索工具

专注于获取问题的答案和深度内容，而非链接列表。
"""

import time

import httpx

from src._infrastructure.config import get_settings
from ..core.tool import Tool
from ..context import ToolResult
from .search_common import (
    BaseSearchProvider,
    SearchResult,
    SearchResponse,
    SearchDepth,
    SimpleCache,
    logger,
)


class TavilyProvider(BaseSearchProvider):
    """Tavily 搜索引擎实现 - 专为 LLM 优化的搜索引擎"""

    API_URL = "https://api.tavily.com/search"

    # SearchDepth 映射到 Tavily 的 search_depth
    DEPTH_MAPPING = {
        SearchDepth.ULTRA_FAST: "ultra-fast",
        SearchDepth.FAST: "fast",
        SearchDepth.BASIC: "basic",
        SearchDepth.ADVANCED: "advanced",
    }

    def __init__(
            self,
            timeout: float = 10.0
    ):
        super().__init__(name="tavily", priority=0, timeout=timeout)
        self.api_key = get_settings().tavily_api_key
        if not self.api_key:
            logger.warning("[Tavily] 未配置 API Key，provider 不可用")

    def is_available(self) -> bool:
        return (
                self.api_key is not None
                and self.health.status.value != "unavailable"
        )

    async def search(
            self,
            query: str,
            max_results: int = 5,
            search_depth: SearchDepth = SearchDepth.BASIC,
            **kwargs
    ) -> SearchResponse:
        if not self.is_available():
            raise Exception("Tavily provider 不可用：缺少 API Key")

        start_time = time.time()

        # 构建请求参数
        payload = {
            "query": query,
            "search_depth": self.DEPTH_MAPPING[search_depth],
            "max_results": min(max_results, 20),
            # 默认启用这些选项，因为 Tavily 的核心价值就是提供完整内容
            "include_answer": kwargs.get("include_answer", True),
            "include_raw_content": kwargs.get("include_raw_content", True),
            "include_images": kwargs.get("include_images", False),
            "include_image_descriptions": kwargs.get("include_image_descriptions", False),
            "include_favicon": kwargs.get("include_favicon", False),
        }

        # 可选参数
        if "topic" in kwargs:
            payload["topic"] = kwargs["topic"]
        if "time_range" in kwargs:
            payload["time_range"] = kwargs["time_range"]
        if "start_date" in kwargs:
            payload["start_date"] = kwargs["start_date"]
        if "end_date" in kwargs:
            payload["end_date"] = kwargs["end_date"]
        if "include_domains" in kwargs:
            payload["include_domains"] = kwargs["include_domains"]
        if "exclude_domains" in kwargs:
            payload["exclude_domains"] = kwargs["exclude_domains"]
        if "country" in kwargs:
            payload["country"] = kwargs["country"]

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.API_URL,
                    json=payload,
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json"
                    }
                )
                response.raise_for_status()
                data = response.json()

                # 解析结果
                results = []
                for item in data.get("results", []):
                    results.append(SearchResult(
                        title=item.get("title", ""),
                        url=item.get("url", ""),
                        snippet=item.get("content", ""),
                        content=item.get("content", ""),  # Tavily 的 content 就是完整内容
                        score=item.get("score", 0.0),
                        raw_content=item.get("raw_content"),
                        favicon=item.get("favicon"),
                    ))

                response_time = time.time() - start_time
                self.record_success(response_time)

                return SearchResponse(
                    query=query,
                    results=results,
                    answer=data.get("answer"),
                    images=data.get("images", []),
                    provider=self.name,
                    response_time=response_time,
                    metadata={
                        "auto_parameters": data.get("auto_parameters"),
                        "request_id": data.get("request_id"),
                    }
                )

        except httpx.HTTPStatusError as e:
            self.record_failure()
            raise Exception(self.format_api_error(e))
        except Exception as e:
            self.record_failure()
            raise Exception(f"Tavily 搜索失败: {str(e)}")


class TavilySearchTool(Tool):
    """Tavily Search Tool - 专为 LLM Agent 优化的搜索工具

    专注于获取问题的答案和深度内容，而非链接列表。
    """

    name = "tavily_search"
    description = """Search the internet and get AI-generated answers with full content using Tavily.

This tool is optimized for LLM agents and returns integrated answers and complete content, not just link lists.

Use cases:
- Get direct answers to questions (e.g., "What is quantum computing?")
- Get in-depth content and explanations (e.g., "Explain how React hooks work")
- Search for latest news with AI summaries (e.g., "Latest AI developments in 2026")
- Compare and analyze topics (e.g., "Compare Python vs JavaScript")

Features:
- AI-generated answers to your queries
- Full webpage content (not just snippets)
- Image search support
- Multiple search depths (ultra_fast, fast, basic, advanced)
- Time range filtering
- Domain filtering

DO NOT use this tool for:
- Finding website links (use web_search instead)
- Getting a list of resources (use web_search instead)

This tool uses Tavily API which costs 1-2 API credits per search."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The question or topic to search for. Be specific and clear."
            },
            "max_results": {
                "type": "integer",
                "description": "Number of search results to return. Default 5, maximum 20.",
                "default": 5,
                "minimum": 1,
                "maximum": 20
            },
            "search_depth": {
                "type": "string",
                "description": "Search depth: ultra_fast (lowest latency), fast, basic (balanced, recommended), advanced (highest quality, 2 credits)",
                "enum": ["ultra_fast", "fast", "basic", "advanced"],
                "default": "basic"
            },
            "include_answer": {
                "type": "boolean",
                "description": "Include AI-generated answer to the query. Default True.",
                "default": True
            },
            "include_images": {
                "type": "boolean",
                "description": "Include related images in the results. Default False.",
                "default": False
            },
            "topic": {
                "type": "string",
                "description": "Search topic category: general, news, finance. Default general.",
                "enum": ["general", "news", "finance"],
                "default": "general"
            },
            "time_range": {
                "type": "string",
                "description": "Filter results by time range: day, week, month, year",
                "enum": ["day", "week", "month", "year"]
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
        self.provider = TavilyProvider()
        self.cache = SimpleCache(ttl=3600)  # 1 小时缓存

    def _format_unavailable_message(self) -> str:
        """格式化不可用消息"""
        return (
            "Tavily 搜索不可用: 未配置 TAVILY_API_KEY\n\n"
            "请设置环境变量: export TAVILY_API_KEY='your-api-key'\n"
            "或使用其他搜索工具：\n"
            "- web_search: 传统搜索\n"
            "- exa_search: 神经搜索\n"
            "- you_search: 统一搜索"
        )

    def _format_error_message(self, error: Exception) -> str:
        """格式化错误消息"""
        return (
            f"搜索失败: {str(error)}\n\n"
            f"提示: 如果 Tavily 不可用，可以使用 web_search 工具进行传统搜索"
        )

    async def execute(
            self,
            query: str = "",
            max_results: int = 5,
            search_depth: str = "basic",
            include_answer: bool = True,
            include_images: bool = False,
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
        try:
            depth = SearchDepth(search_depth)
        except ValueError:
            depth = SearchDepth.BASIC

        logger.info(f"[TavilySearchTool] 开始搜索: query='{query}', depth={depth.value}")

        # 4. 缓存检查
        if use_cache:
            cached = self.cache.get(
                query, max_results,
                search_depth=depth,
                include_answer=include_answer,
                **kwargs
            )
            if cached:
                logger.info(f"[TavilySearchTool] 使用缓存结果")
                return ToolResult(output=self._format_response(cached))

        # 5. 执行搜索
        try:
            response = await self.provider.search(
                query=query,
                max_results=max_results,
                search_depth=depth,
                include_answer=include_answer,
                include_images=include_images,
                **kwargs
            )

            # 缓存结果
            if use_cache:
                self.cache.set(
                    query, max_results, response,
                    search_depth=depth,
                    include_answer=include_answer,
                    **kwargs
                )

            return ToolResult(output=self._format_response(response))

        except Exception as e:
            logger.error(f"[TavilySearchTool] 搜索失败: {str(e)}")
            return ToolResult(output=self._format_error_message(e))

    def _format_response(self, response: SearchResponse) -> str:
        """格式化搜索响应"""
        lines = []

        # 标题
        cache_tag = " [缓存]" if response.cached else ""
        lines.append(
            f"🔍 Tavily 搜索结果 ({len(response.results)} 条) - "
            f"耗时: {response.response_time:.2f}s{cache_tag}\n"
        )

        # AI 答案（核心价值）
        if response.answer:
            lines.append("=" * 60)
            lines.append("📝 AI 答案:")
            lines.append("=" * 60)
            lines.append(response.answer)
            lines.append("=" * 60)
            lines.append("")

        # 详细结果
        if response.results:
            lines.append("📚 详细来源:\n")
            for i, result in enumerate(response.results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")
                if result.score > 0:
                    lines.append(f"   相关度: {result.score:.2f}")
                if result.content:
                    # 显示内容摘要（前 300 字符）
                    content_preview = result.content[:300]
                    if len(result.content) > 300:
                        content_preview += "..."
                    lines.append(f"   内容: {content_preview}")
                lines.append("")

        # 图片（如果有）
        if response.images:
            lines.append(f"🖼️  相关图片 ({len(response.images)} 张):")
            for img in response.images[:5]:  # 最多显示 5 张
                url = img.get('url', '')
                desc = img.get('description', '')
                if desc:
                    lines.append(f"   - {desc}: {url}")
                else:
                    lines.append(f"   - {url}")
            lines.append("")

        # 元数据
        if response.metadata.get("request_id"):
            lines.append(f"Request ID: {response.metadata['request_id']}")

        return "\n".join(lines)
