"""上下文管理类型定义"""
from enum import Enum
from pydantic import BaseModel


class ContextTier(str, Enum):
    """上下文层级"""
    HOT = "hot"    # 主上下文，直接发送给 LLM
    WARM = "warm"  # 扩展上下文，会话级缓存，按需检索
    COLD = "cold"  # 冷存储，持久化归档（P5 实现）


class ContentRef(BaseModel):
    """内容引用，用于跨层访问 Warm Context"""
    ref_id: str           # 引用 ID
    tier: ContextTier     # 存储层级
    content_type: str     # 内容类型: tool_result / resource
    summary: str          # 摘要，放入 Hot Context
    metadata: dict = {}


class WarmContent(BaseModel):
    """Warm Context 存储内容结构"""
    content: str
    content_type: str
    source_type: str | None = None
    char_count: int
    line_count: int
    detected_format: str
    source_tool: str | None = None
    created_at: float
    metadata: dict = {}
    line_offsets: list[int] | None = None

    @classmethod
    def create(
            cls,
            content: str,
            content_type: str = "tool_result",
            source_type: str | None = None,
            source_tool: str | None = None,
            filename: str | None = None,
            metadata: dict | None = None,
            build_line_index: bool = False,
    ) -> "WarmContent":
        import time
        line_offsets = None
        if build_line_index:
            line_offsets = [0]
            for i, ch in enumerate(content):
                if ch == '\n':
                    line_offsets.append(i + 1)

        return cls(
            content=content,
            content_type=content_type,
            source_type=source_type or cls._infer_source_type(source_tool),
            char_count=len(content),
            line_count=content.count('\n') + 1,
            detected_format=cls._detect_format(content, filename, source_tool),
            source_tool=source_tool,
            created_at=time.time(),
            metadata=metadata or {},
            line_offsets=line_offsets,
        )

    @staticmethod
    def _infer_source_type(source_tool: str | None) -> str | None:
        if not source_tool:
            return None
        tool_source_map = {
            "web_fetch": "web",
            "web_search": "web",
            "file_read": "file",
            "shell": "shell",
            "python": "shell",
            "http_request": "api",
        }
        return tool_source_map.get(source_tool)

    @staticmethod
    def _detect_format(content: str, filename: str | None = None, source_tool: str | None = None) -> str:
        if not content:
            return "Empty"

        if filename:
            ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
            ext_format_map = {
                "py": "Code/Python",
                "js": "Code/JavaScript",
                "ts": "Code/TypeScript",
                "java": "Code/Java",
                "go": "Code/Go",
                "rs": "Code/Rust",
                "c": "Code/C",
                "cpp": "Code/C++",
                "h": "Code/C",
                "html": "HTML",
                "htm": "HTML",
                "xml": "XML",
                "json": "JSON",
                "yaml": "YAML",
                "yml": "YAML",
                "md": "Markdown",
                "markdown": "Markdown",
                "txt": "Text",
                "csv": "CSV",
                "sql": "SQL",
                "sh": "Shell",
                "bash": "Shell",
            }
            if ext in ext_format_map:
                return ext_format_map[ext]

        if source_tool in ("web_fetch", "web_search"):
            sample = content[:500].lower()
            if "<html" in sample or "<!doctype" in sample:
                return "HTML"
            return "Web"

        sample = content[:300].lower()
        if "<html" in sample or "<!doctype" in sample:
            return "HTML"
        if sample.lstrip().startswith(("{", "[")):
            return "JSON"
        if "import " in sample or "def " in sample or "class " in sample:
            return "Code"
        if sample.startswith("<?xml") or sample.startswith("<"):
            return "XML"
        if content.count("\n") < 3 and len(content) < 100:
            return "Text"
        return "Document"

    def get_line_at_offset(self, offset: int) -> int:
        if self.line_offsets:
            import bisect
            return bisect.bisect_right(self.line_offsets, offset)
        return self.content[:offset].count('\n') + 1


class ContextConfig(BaseModel):
    """上下文配置"""
    max_hot_tokens: int = 40000           # Hot Context token 预算
    max_recent_turns: int = 6             # 滑动窗口保留轮次
    summary_threshold_turns: int = 10     # 触发 LLM 摘要的轮次阈值
    tool_result_summary_tokens: int = 300 # 工具结果摘要 token 上限
    split_threshold: int = 1000           # 分流阈值（字符数）
    session_ttl_seconds: int = 7200       # 会话 TTL（2小时）
    compression_enabled: bool = True      # 是否启用压缩
