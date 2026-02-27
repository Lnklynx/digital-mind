"""工具执行上下文"""
from dataclasses import dataclass, field
from typing import Optional

from pydantic import BaseModel, Field

from src._infrastructure.event.domain import BrowserFrameData


@dataclass
class ToolExecutionContext:
    """工具执行上下文

    只包含执行所需的标识符和元数据，不包含服务依赖。
    工具通过依赖注入获取所需的服务引用。
    """
    task_id: str
    conversation_id: str
    tool_call_id: str = ""
    search_scope: dict = field(default=None)
    metadata: dict = field(default_factory=dict)


class PendingUserInput(BaseModel):
    """待处理的用户输入请求"""
    tool_call_id: str = Field(..., description="工具调用ID")
    question: str = Field(..., description="需要向用户提出的问题")
    tool_name: Optional[str] = Field(default=None, description="工具名称")
    timeout: int = Field(default=3600, description="等待超时时间（秒）")


class ToolResult(BaseModel):
    """工具执行结果"""
    output: str
    raw_output: Optional[str] = None
    ref_id: Optional[str] = None
    pending_user_input: Optional[PendingUserInput] = None
    skip_compression: bool = False
    browser_frame: Optional[BrowserFrameData] = None
    images: Optional[list[str]] = None  # 生成的图像 URL 列表（如 generate_image 工具）