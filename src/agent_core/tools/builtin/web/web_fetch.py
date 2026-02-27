"""URL content fetch tool with intelligent content extraction"""

import time
from dataclasses import dataclass

import httpx

from src._shared.utils.logger import get_logger

from ...context import ToolResult
from ...core.tool import Tool

logger = get_logger(__name__)

# 常量
MAX_DOWNLOAD_SIZE = 5 * 1024 * 1024  # 5MB
HARD_LIMIT_CHARS = 15_000
DEFAULT_MAX_LENGTH = 6000
ALLOWED_CONTENT_TYPES = ["text/html", "text/plain"]
CACHE_TTL = 300
MAX_CACHE_ENTRIES = 50
USER_AGENT = "Mozilla/5.0 (compatible; DigitalMindBot/1.0)"
TRUNCATE_HINT = "\n\n---\n[提示: 内容已截断，可使用 filter_query 参数提取与特定关键词相关的段落]"


@dataclass
class _CachedWebContent:
    content: str
    metadata: dict
    fetched_at: float


_web_fetch_cache: dict[tuple[str, str], _CachedWebContent] = {}


def _normalize_url(url: str) -> str:
    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url.rstrip("/") if len(url) > 8 else url


def _get_cached(cid: str, url: str) -> _CachedWebContent | None:
    key = (cid, _normalize_url(url))
    entry = _web_fetch_cache.get(key)
    if not entry or time.time() - entry.fetched_at > CACHE_TTL:
        if entry:
            del _web_fetch_cache[key]
        return None
    return entry


def _put_cache(cid: str, url: str, content: str, metadata: dict) -> None:
    if len(_web_fetch_cache) >= MAX_CACHE_ENTRIES:
        oldest = min(_web_fetch_cache, key=lambda k: _web_fetch_cache[k].fetched_at)
        del _web_fetch_cache[oldest]
    _web_fetch_cache[(cid, _normalize_url(url))] = _CachedWebContent(
        content=content, metadata=metadata, fetched_at=time.time()
    )


class WebFetchTool(Tool):
    """Fetch URL content with intelligent extraction"""

    name = "web_fetch"
    description = """Fetch and extract main content from a URL.

Use cases:
- Read web articles and blog content
- Get API documentation and technical docs
- Extract key information from web pages

Features:
- Intelligent main content extraction (removes ads, navigation, sidebars)
- Smart truncation preserving key information (head + tail)
- Outputs Markdown format for better readability
- 30-second timeout protection

Note: Content is truncated by default to ~6000 chars. For large pages, use filter_query to extract relevant paragraphs by keyword."""

    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL address to fetch content from. Supports http:// and https:// protocols. If protocol is omitted, https:// will be added automatically."
            },
            "extract_content": {
                "type": "boolean",
                "description": "Whether to intelligently extract main content (removes ads, navigation, sidebars). Set False to return raw HTML/text. Default True",
                "default": True
            },
            "truncate": {
                "type": "boolean",
                "description": "Whether to truncate content to max_length. Default True to avoid context bloat",
                "default": True
            },
            "max_length": {
                "type": "integer",
                "description": "Maximum characters when truncate=True. Default 6000. Set higher (up to 15000) if you need more detail",
                "default": 6000,
                "minimum": 100,
                "maximum": 15000
            },
            "output_format": {
                "type": "string",
                "description": "Output format when extract_content=True: 'markdown' (preserves structure) or 'txt' (plain text)",
                "enum": ["markdown", "txt"],
                "default": "markdown"
            },
            "include_links": {
                "type": "boolean",
                "description": "Whether to preserve links when extract_content=True. Default True",
                "default": True
            },
            "filter_query": {
                "type": "string",
                "description": "When content is large, extract paragraphs matching these keywords instead of truncating. Use when you need specific info from a truncated page"
            },
            "filter_top_k": {
                "type": "integer",
                "description": "When filter_query is used, max number of relevant paragraphs to return. Default 5",
                "default": 5,
                "minimum": 1,
                "maximum": 20
            }
        },
        "required": ["url"]
    }

    async def execute(
            self,
            url: str = "",
            extract_content: bool = True,
            truncate: bool = True,
            max_length: int = DEFAULT_MAX_LENGTH,
            output_format: str = "markdown",
            include_links: bool = True,
            filter_query: str | None = None,
            filter_top_k: int = 5,
            _conversation_id: str = "",
            **kwargs
    ) -> ToolResult:
        if not url.strip():
            return ToolResult(output="错误: URL 不能为空")
        url = url if url.startswith(("http://", "https://")) else "https://" + url
        if output_format == "text":
            output_format = "txt"

        cid = (_conversation_id or "").strip()
        if cid:
            cached = _get_cached(cid, url)
            if cached:
                logger.info(f"[WebFetchTool] 缓存命中 url='{url}'")
                content, metadata = self._apply_filter_or_truncate(
                    cached.content, dict(cached.metadata),
                    filter_query, truncate, max_length, filter_top_k
                )
                return ToolResult(output=self._format_output(url, content, metadata))

        logger.info(f"[WebFetchTool] url='{url}' extract={extract_content} truncate={truncate} max_length={max_length} filter_query={filter_query or ''}")

        try:
            raw_content, content_type = await self._fetch_raw(url)
            content, metadata = self._extract_or_raw(raw_content, content_type, extract_content, output_format, include_links)
            if cid:
                _put_cache(cid, url, content, metadata)

            content, metadata = self._apply_filter_or_truncate(content, metadata, filter_query, truncate, max_length, filter_top_k)
            return ToolResult(output=self._format_output(url, content, metadata))
        except httpx.HTTPStatusError as e:
            return ToolResult(output=f"HTTP 错误 {e.response.status_code}: {url}")
        except httpx.TimeoutException:
            return ToolResult(output=f"请求超时: {url}")
        except Exception as e:
            logger.error(f"[WebFetchTool] 获取失败: {e}", exc_info=True)
            return ToolResult(output=f"获取失败: {str(e)}")

    def _apply_filter_or_truncate(
            self,
            content: str,
            metadata: dict,
            filter_query: str | None,
            truncate: bool,
            max_length: int,
            filter_top_k: int
    ) -> tuple[str, dict]:
        """统一处理 filter/truncate/硬限制"""
        if filter_query and filter_query.strip():
            content, meta = self._filter_by_query(content, filter_query.strip(), filter_top_k, len(content))
            metadata.update(meta)
        elif truncate:
            orig_len = len(content)
            content = self._smart_truncate(content, max_length)
            if orig_len > max_length:
                content += TRUNCATE_HINT

        if len(content) > HARD_LIMIT_CHARS:
            logger.warning(f"[WebFetchTool] 内容超过硬限制 ({len(content)} > {HARD_LIMIT_CHARS})，强制截断")
            content = self._smart_truncate(content, HARD_LIMIT_CHARS)
            content += f"\n\n---\n[安全保护: 内容已强制截断至 {HARD_LIMIT_CHARS} 字符]"
        return content, metadata

    async def _fetch_raw(self, url: str) -> tuple[str, str]:
        """抓取原始内容，返回 (raw_content, content_type)"""
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            response = await client.get(url, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()

        content_length = response.headers.get("content-length")
        if content_length and int(content_length) > MAX_DOWNLOAD_SIZE:
            size_mb = int(content_length) / (1024 * 1024)
            raise ValueError(f"文件过大 ({size_mb:.2f}MB)，超过 5MB 限制")

        content_type = response.headers.get("content-type", "")
        if not any(t in content_type for t in ALLOWED_CONTENT_TYPES):
            raise ValueError(f"不支持的内容类型 '{content_type}'，仅支持 HTML 和纯文本")

        if content_length:
            return response.text, content_type

        logger.info("[WebFetchTool] 响应无 Content-Length，使用流式下载")
        chunks, total = [], 0
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            async with client.stream("GET", url, headers={"User-Agent": USER_AGENT}) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes():
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_SIZE:
                        raise ValueError(f"下载超过 5MB 限制（已下载 {total / (1024 * 1024):.2f}MB）")
                    chunks.append(chunk)
        return b"".join(chunks).decode("utf-8", errors="ignore"), content_type

    def _extract_or_raw(
            self,
            raw_content: str,
            content_type: str,
            extract_content: bool,
            output_format: str,
            include_links: bool
    ) -> tuple[str, dict]:
        """提取或返回原始内容"""
        if extract_content and "text/html" in content_type:
            return self._extract_content(raw_content, output_format, include_links)
        return raw_content, {}

    def _extract_content(
            self,
            html: str,
            output_format: str = "markdown",
            include_links: bool = True
    ) -> tuple[str, dict]:
        try:
            import trafilatura
            from trafilatura.settings import use_config

            config = use_config()
            config.set("DEFAULT", "EXTRACTION_TIMEOUT", "30")
            content = trafilatura.extract(
                html, output_format=output_format, include_links=include_links,
                include_tables=True, include_images=False, favor_precision=True, config=config
            )
            meta = trafilatura.extract_metadata(html)
            metadata = {}
            if meta:
                metadata = {"title": meta.title, "author": meta.author, "date": meta.date, "sitename": meta.sitename}
            if not content:
                content = self._fallback_extract(html)
            return content or "", metadata
        except ImportError:
            logger.warning("[WebFetchTool] trafilatura 未安装，使用回退方法")
            return self._fallback_extract(html), {}

    def _fallback_extract(self, html: str) -> str:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "advertisement"]):
                tag.decompose()
            lines = [l.strip() for l in soup.get_text(separator="\n", strip=True).splitlines() if l.strip()]
            return "\n".join(lines)
        except ImportError:
            import re
            t = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
            t = re.sub(r'<style[^>]*>.*?</style>', '', t, flags=re.DOTALL | re.IGNORECASE)
            t = re.sub(r'<[^>]+>', ' ', t)
            return re.sub(r'\s+', ' ', t).strip()

    def _chunk_content(self, content: str) -> list[str]:
        chunks = [b.strip() for b in content.split("\n\n") if b.strip()]
        return chunks if chunks else ([content.strip()] if content.strip() else [])

    def _score_chunk(self, chunk: str, query: str) -> float:
        terms = {t for t in query.lower().split() if len(t) > 1}
        if not terms:
            return 0.0
        c_lower = chunk.lower()
        hits = sum(1 for t in terms if t in c_lower)
        return hits * 2.0 + hits / len(terms)

    def _filter_by_query(
            self,
            content: str,
            query: str,
            top_k: int,
            total_chars: int
    ) -> tuple[str, dict]:
        chunks = self._chunk_content(content)
        if not chunks:
            return content[:2000] + "\n\n*未找到相关段落*", {"filtered": True, "matched": 0}

        scored = [(self._score_chunk(t, query), t) for t in chunks]
        scored.sort(key=lambda x: -x[0])
        matched_total = sum(1 for s, _ in scored if s > 0)
        top = [t for s, t in scored[:top_k] if s > 0]
        if not top:
            return content[:2000] + "\n\n*未找到与关键词相关的段落*", {"filtered": True, "matched": 0}

        parts = [f"### 段落 {i + 1}\n{p}" for i, p in enumerate(top)]
        hint = f"\n\n---\n[从 {total_chars:,} 字符中提取 {len(top)} 个相关段落"
        if matched_total > top_k:
            hint += f"，共 {matched_total} 个匹配，可增大 filter_top_k 获取更多"
        hint += "]"
        meta = {"filtered": True, "query": query, "matched": len(top), "total_matched": matched_total}
        return "\n\n".join(parts) + hint, meta

    def _smart_truncate(self, content: str, max_length: int) -> str:
        if not content or len(content) <= max_length:
            return content

        head_budget = int(max_length * 0.7)
        tail_budget = max_length - head_budget - 100
        paragraphs = content.split("\n\n")

        head_parts, head_len, head_idx = [], 0, 0
        for i, para in enumerate(paragraphs):
            pl = len(para) + 2
            if head_len + pl > head_budget:
                if not head_parts:
                    head_parts.append(self._truncate_at_sentence(para, head_budget - 50))
                    head_idx = i + 1
                break
            head_parts.append(para)
            head_len += pl
            head_idx = i + 1

        tail_parts, tail_len = [], 0
        for para in reversed(paragraphs[head_idx:]):
            pl = len(para) + 2
            if tail_len + pl > tail_budget:
                break
            tail_parts.insert(0, para)
            tail_len += pl

        head_text = "\n\n".join(head_parts)
        tail_text = "\n\n".join(tail_parts) if tail_parts else ""
        omitted = len(content) - len(head_text) - len(tail_text)
        if tail_text:
            return f"{head_text}\n\n---\n[... 省略 {omitted:,} 字符 ...]\n---\n\n{tail_text}"
        return f"{head_text}\n\n---\n[内容已截断: 显示 {len(head_text):,}/{len(content):,} 字符]"

    def _truncate_at_sentence(self, text: str, max_length: int) -> str:
        if len(text) <= max_length:
            return text
        truncated = text[:max_length]
        endings = ['. ', '。', '！', '？', '! ', '? ', '\n']
        best = -1
        for e in endings:
            pos = truncated.rfind(e)
            if pos > best and pos > max_length * 0.5:
                best = pos + len(e)
        return (truncated[:best].rstrip() if best > 0 else truncated.rstrip()) + "..."

    def _format_output(self, url: str, content: str, metadata: dict) -> str:
        lines = ["## 页面信息", f"- URL: {url}"]
        for k, label in [("title", "标题"), ("sitename", "来源"), ("author", "作者"), ("date", "日期")]:
            if metadata.get(k):
                lines.append(f"- {label}: {metadata[k]}")
        if metadata.get("filtered") and metadata.get("query"):
            lines.append(f"- 过滤关键词: {metadata['query']}")
        lines.extend(["", "## 主要内容", ""])
        lines.append(content if content else "*未能提取到主要内容*")
        return "\n".join(lines)
