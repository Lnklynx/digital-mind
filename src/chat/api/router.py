"""新架构聊天路由 - 真正简化版

展示重构后的本质区别：Router只需要几行代码。
"""
import asyncio
import logging

from fastapi import APIRouter, Depends

from src.chat import ChatService
from src._shared.kernel.responses import StandardResponse, success_response, error_response
from src.task import TaskStatus, TaskApplicationService
from src.usage import UsageService
from src._interfaces.api.dependencies import get_chat_service, get_task_application_service, get_event_query_service
from src._interfaces.api.schemas.request import ChatRequest, ChatTaskResponse, ResumeRequest, UsageResponse, HistoryResponse, HistoryEventItem
from src.event.application import EventQueryService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/completion",
             response_model=StandardResponse[ChatTaskResponse],
             summary="发送新消息（新架构 - 真正简化版）")
async def chat_completion(req: ChatRequest,
                          chat_service: ChatService = Depends(get_chat_service), ) -> StandardResponse:
    """发送新消息，启动新的聊天任务"""
    task_id = await chat_service.execute_chat_task(req)
    return success_response(data=ChatTaskResponse(
        task_id=task_id,
        conversation_uid=req.conversation_uid,
        status=TaskStatus.PENDING.value
    ))


@router.post("/resume",
             response_model=StandardResponse[ChatTaskResponse],
             summary="恢复等待用户输入的任务")
async def resume_task(
        req: ResumeRequest,
        chat_service: ChatService = Depends(get_chat_service),
        task_service: TaskApplicationService = Depends(get_task_application_service),
) -> StandardResponse:
    """恢复等待用户输入的任务

    当任务因ask_user工具而暂停时，使用此接口提供用户输入并恢复任务。
    """
    # 查找等待用户输入的任务
    waiting_task = await task_service.get_waiting_task(req.conversation_uid)
    if not waiting_task:
        return error_response(500, data=ChatTaskResponse(
            task_id="",
            conversation_uid=req.conversation_uid,
            status="not_found"
        ), message="该会话没有等待用户输入的任务")

    task_id = waiting_task.task_id
    # 后台执行恢复任务
    asyncio.create_task(chat_service.resume_task(task_id, req.message))
    return success_response(data=ChatTaskResponse(
        task_id=task_id,
        conversation_uid=req.conversation_uid,
        status=TaskStatus.RUNNING.value
    ))


@router.get("/history/{conversation_uid}",
            response_model=StandardResponse[HistoryResponse],
            summary="获取会话历史")
async def get_history(
        conversation_uid: str,
        event_query_service: EventQueryService = Depends(get_event_query_service),
) -> StandardResponse:
    """获取会话历史（仅返回内容事件）"""
    events = await event_query_service.get_events_by_conversation(conversation_uid, limit=10000)

    content_events = [
        HistoryEventItem(
            event_type=e["event_type"],
            event_data=e["event_data"],
            event_timestamp=e["event_timestamp"]
        )
        for e in events if e["event_type"].startswith("content.")
    ]

    return success_response(data=HistoryResponse(
        conversation_uid=conversation_uid,
        events=content_events
    ))


# ========== Token 用量 API ==========

@router.get("/usage/{conversation_uid}",
            response_model=StandardResponse[UsageResponse],
            summary="获取会话 Token 用量")
async def get_usage(conversation_uid: str) -> StandardResponse:
    """获取会话累计 Token 用量"""
    session_total = await UsageService.get_session_total(conversation_uid)
    return success_response(data=UsageResponse(
        session_total=session_total,
        context_limit=262144  # TODO: 从模型配置读取 (qwen3-max: 256K)
    ))
