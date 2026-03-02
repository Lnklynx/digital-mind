from __future__ import annotations

from datetime import datetime
from typing import Union, List, Dict, Any, Optional

from pydantic import BaseModel, Field


# ========== 基础模型 ==========
class BaseEventData(BaseModel):
    """事件数据基类"""
    message: str = Field(default="", description="可选的提示消息")


# ========== 状态事件数据模型 ==========
class TaskStatusData(BaseEventData):
    """任务状态事件数据"""
    pass


class LLMStatusData(BaseEventData):
    """LLM调用状态事件数据"""
    model: str | None = Field(default=None, description="使用的模型名称")
    has_tool_calls: bool | None = Field(default=None, description="是否包含工具调用")
    tool_names: List[str] | None = Field(default=None, description="工具名称列表")


class ToolStatusData(BaseModel):
    """工具执行状态事件数据"""
    tool_name: str = Field(..., description="工具名称")
    tool_call_id: str = Field(..., description="工具调用唯一标识")
    args: Dict[str, Any] | None = Field(default=None, description="工具调用参数")
    success: bool | None = Field(default=None, description="执行是否成功")


# ========== 元数据模型 ==========
class UsageMeta(BaseModel):
    """Token 用量元数据"""
    context_current: int = Field(..., description="当前上下文占用 token")
    context_limit: int = Field(..., description="模型上下文窗口限制")


class EventMetadata(BaseModel):
    """事件元数据"""
    usage: Optional[UsageMeta] = None


# ========== 内容事件数据模型 ==========
class AgentThoughtData(BaseModel):
    """Agent思考过程数据 - 对应LLM返回的带工具调用的AIMessage"""
    content: Optional[str] = Field(default=None, description="LLM生成的文本内容（可能包含说明文字）")
    reasoning_content: Optional[str] = Field(default=None, description="深度思考模式的思考过程内容")
    tool_calls: Optional[List[Dict[str, Any]]] = None
    metadata: Optional[EventMetadata] = None


class FinalAnswerData(BaseModel):
    """最终答案数据 - 交付给用户的最终回复"""
    content: str = Field(..., description="最终答案内容")
    finish_reason: str = Field(default="stop", description="完成原因")
    metadata: Optional[EventMetadata] = None


class StreamChunkData(BaseModel):
    """流式内容片段数据"""
    content: str = Field(default="", description="文本片段")
    chunk_type: str = Field(default="text", description="chunk 类型: text, reasoning, tool_call_start, tool_call_args")
    tool_call_id: Optional[str] = Field(default=None, description="工具调用ID")
    tool_name: Optional[str] = Field(default=None, description="工具名称")


class BrowserFrameData(BaseModel):
    """浏览器帧数据"""
    frame_id: str = Field(..., description="帧唯一标识")
    url: str = Field(default="", description="当前页面 URL")
    title: str = Field(default="", description="当前页面标题")
    resource_id: str = Field(..., description="截图资源 ID")
    width: int = Field(default=1280, description="帧宽度")
    height: int = Field(default=720, description="帧高度")
    timestamp: float = Field(..., description="截图时间戳")


class ToolResultData(BaseModel):
    """工具执行结果数据 - 完整的工具调用信息（输入+输出）"""
    tool_name: str = Field(..., description="工具名称")
    tool_call_id: str = Field(..., description="工具调用唯一标识")
    tool_input: Dict[str, Any] = Field(..., description="工具输入参数")
    tool_output: str = Field(..., description="工具输出结果")
    browser_frame: Optional[BrowserFrameData] = Field(default=None, description="浏览器截图帧（browser_use工具专用）")
    generated_images: Optional[List[str]] = Field(default=None, description="生成的图像 URL 列表（generate_image 工具专用，供前端预览）")


class UserMessageData(BaseModel):
    """用户消息数据"""
    content: str = Field(..., description="用户消息内容")
    resource_ids: Optional[List[str]] = Field(default=None, description="附带的资源 ID 列表，供前端预览")


class UserInputRequestData(BaseModel):
    """用户输入请求数据"""
    question: str = Field(..., description="需要向用户提出的问题（可在文本中自然地包含选项）")
    tool_call_id: str = Field(..., description="工具调用ID")
    timeout: int = Field(default=3600, description="等待超时时间（秒）")


class UserResponseData(BaseModel):
    """用户响应数据"""
    content: str = Field(..., description="用户响应内容")
    tool_call_id: str = Field(..., description="对应的工具调用ID")


# ========== 文件交付数据模型 ==========
class DeliveryFile(BaseModel):
    """交付文件信息"""
    file_id: str = Field(..., description="文件唯一标识")
    filename: str = Field(..., description="文件名")
    file_type: str = Field(..., description="文件类型: markdown, text, json, html, code, archive, image, pdf, other")
    size: int = Field(..., description="文件大小（字节）")
    mime_type: str = Field(..., description="MIME 类型")
    download_url: str = Field(..., description="下载链接")
    preview_url: Optional[str] = Field(default=None, description="预览链接（小文件可直接预览）")
    content: Optional[str] = Field(default=None, description="文件内容（小文件可直接返回）")
    created_at: str = Field(..., description="创建时间")


class FilesDeliveryData(BaseModel):
    """文件交付事件数据"""
    task_id: str = Field(..., description="任务ID")
    files: List[DeliveryFile] = Field(default_factory=list, description="交付的文件列表")
    message: Optional[str] = Field(default=None, description="交付说明消息")


# ========== 事件类型定义 ==========
class EventType:
    """标准事件类型常量"""
    # 状态事件：任务生命周期
    STATUS_TASK_STARTED = "status.task.started"
    STATUS_TASK_COMPLETED = "status.task.completed"
    STATUS_TASK_FAILED = "status.task.failed"
    STATUS_TASK_CANCELLED = "status.task.cancelled"

    # 状态事件：LLM调用
    STATUS_LLM_CALLING = "status.llm.calling"

    # 状态事件：工具执行
    STATUS_TOOL_EXECUTING = "status.tool.executing"

    # 内容事件：用户消息
    CONTENT_USER_MESSAGE = "content.user.message"

    # 内容事件：Agent思考过程
    CONTENT_AGENT_THOUGHT = "content.agent.thought"

    # 内容事件：最终答案
    CONTENT_MESSAGE_FINAL = "content.message.final"

    # 内容事件：工具结果
    CONTENT_TOOL_RESULT = "content.tool.result"

    # 内容事件：用户输入请求
    CONTENT_USER_INPUT_REQUESTED = "content.user.input.requested"

    # 内容事件：用户响应
    CONTENT_USER_RESPONSE = "content.user.response"

    # 内容事件：上下文已满
    CONTENT_CONTEXT_EXHAUSTED = "content.context.exhausted"

    # 状态事件：浏览器生命周期
    STATUS_BROWSER_STARTED = "status.browser.started"
    STATUS_BROWSER_STOPPED = "status.browser.stopped"

    # 内容事件：浏览器帧
    CONTENT_BROWSER_FRAME = "content.browser.frame"

    # 内容事件：文件交付
    CONTENT_FILES_DELIVERY = "content.files.delivery"

    # 流式事件：内容片段（新增）
    CONTENT_STREAM_CHUNK = "content.stream.chunk"

    # 流式事件：工具调用块（新增）
    CONTENT_STREAM_TOOL_CALL = "content.stream.tool_call"


# ========== 事件数据联合类型 ==========
EventDataUnion = Union[
    TaskStatusData,
    LLMStatusData,
    ToolStatusData,
    UserMessageData,
    AgentThoughtData,
    FinalAnswerData,
    ToolResultData,
    UserResponseData,
    UserInputRequestData,
    BrowserFrameData,
    FilesDeliveryData,
    StreamChunkData,
]

# Backward compatibility alias
EventData = EventDataUnion


# ========== 事件类 ==========
class TaskEvent:
    """强类型的任务事件"""

    def __init__(self, task_id: str, conversation_id: str, event_type: str, data: EventDataUnion):
        self.task_id = task_id
        self.conversation_id = conversation_id
        self.event_type = event_type
        self.timestamp = datetime.now()
        self.data = data

    def to_dict(self) -> dict:
        """转换为字典（用于WebSocket传输）"""
        return {
            "task_id": self.task_id,
            "timestamp": self.timestamp.isoformat(),
            "type": self.event_type,
            "data": self.data.model_dump(exclude_none=True)
        }
