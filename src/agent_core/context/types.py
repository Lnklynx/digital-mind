"""上下文管理类型定义"""
from enum import Enum
from pydantic import BaseModel


class ContextTier(str, Enum):
    """上下文层级"""
    HOT = "hot"  # 主上下文，直接发送给 LLM
    WARM = "warm"  # 扩展上下文，会话级缓存，按需检索
    COLD = "cold"  # 冷存储，持久化归档（P5 实现）


# 工具特定压缩配置
# 不同工具使用不同的压缩阈值和摘要策略
# 参考 Claude 的配置，放宽阈值以保留更多原始信息
TOOL_COMPRESSION_CONFIG: dict[str, dict] = {
    "web_fetch": {
        "threshold": 2000,  # 从 800 调整
        "prompt": "提取网页核心内容，保留标题、关键段落和重要链接",
        "max_summary": 800,  # 从 400 调整
        "preserve_errors": True,
    },
    "code_execution": {
        "threshold": 1500,  # 从 500 调整
        "prompt": "总结执行结果，保留输出值、错误信息、变量状态",
        "max_summary": 600,  # 从 300 调整
        "preserve_errors": True,
    },
    "kb_search": {
        "threshold": 3000,  # 从 1500 调整
        "prompt": "总结检索结果，保留相关度最高的条目和关键信息",
        "max_summary": 1000,  # 从 500 调整
        "preserve_errors": False,
    },
    "shell_execution": {
        "threshold": 1500,  # 从 600 调整
        "prompt": "总结命令输出，保留关键状态、返回值和错误信息",
        "max_summary": 600,  # 从 300 调整
        "preserve_errors": True,
    },
    "web_search": {
        "threshold": 2500,  # 从 1000 调整
        "prompt": "总结搜索结果，保留最相关的条目标题和摘要",
        "max_summary": 800,  # 从 400 调整
        "preserve_errors": False,
    },
}

# 默认压缩配置
DEFAULT_COMPRESSION_CONFIG = {
    "threshold": 2000,  # 从 1000 调整
    "prompt": "提取关键信息，生成简洁摘要",
    "max_summary": 800,  # 从 300 调整
    "preserve_errors": True,
}


def get_tool_compression_config(tool_name: str) -> dict:
    """获取工具特定的压缩配置

    Args:
        tool_name: 工具名称

    Returns:
        压缩配置字典
    """
    return TOOL_COMPRESSION_CONFIG.get(tool_name, DEFAULT_COMPRESSION_CONFIG)


class ContentRef(BaseModel):
    """内容引用，用于跨层访问 Warm Context"""
    ref_id: str  # 引用 ID
    tier: ContextTier  # 存储层级
    content_type: str  # 内容类型: tool_result / resource
    summary: str  # 摘要，放入 Hot Context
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
    """上下文配置

    参考 Claude 的配置：
    - 默认阈值: 100,000 tokens（触发压缩）
    - 峰值性能: 0-50k tokens
    - 逐渐下降: 50k-147k tokens
    """
    max_hot_tokens: int = 100000  # 从 40000 调整，参考 Claude 默认值
    max_recent_turns: int = 6  # 滑动窗口保留轮次
    summary_threshold_turns: int = 10  # 触发 LLM 摘要的轮次阈值
    tool_result_summary_tokens: int = 600  # 工具结果摘要 token 上限（从 300 调整）
    split_threshold: int = 2000  # 分流阈值（从 1000 调整）
    session_ttl_seconds: int = 7200  # 会话 TTL（2小时）
    compression_enabled: bool = True  # 是否启用压缩
    compression_threshold: float = 0.8  # 压缩阈值（80% 使用率触发压缩）
    max_summary_length: int = 2000  # 历史摘要最大长度
