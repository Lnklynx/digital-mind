"""Conversation API 路由

包含：
- 会话 CRUD（/conversations）
- 聊天任务（/chat）
"""

import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException

from src._infrastructure.event import EventService
from src._interfaces.api.dependencies import (
    get_async_session,
    get_chat_service,
    get_conversation_service,
    get_event_service_with_db,
    get_task_application_service,
)
from src._interfaces.api.schemas.request import (
    ChatRequest,
    ChatTaskResponse,
    ConversationCreateRequest,
    ConversationListResponse,
    ConversationResponse,
    HistoryEventItem,
    HistoryResponse,
    ResumeRequest,
    UsageResponse,
)
from src._shared.kernel.responses import (
    StandardResponse,
    error_response,
    success_response,
)
from src.conversation import (
    ConversationService,
    Orchestrator,
    TaskApplicationService,
    TaskStatus,
)
from src.usage import UsageService

logger = logging.getLogger(__name__)

# ========== 会话管理路由 ==========

conversation_router = APIRouter(prefix="/conversations", tags=["conversations"])


@conversation_router.post(
    "",
    response_model=StandardResponse[ConversationResponse],
    summary="创建会话",
)
async def create_conversation(
    req: ConversationCreateRequest,
    convo_service: ConversationService = Depends(get_conversation_service),
) -> StandardResponse:
    """创建新会话"""
    conversation = await convo_service.create(title=req.title)

    response_data = ConversationResponse(
        conversation_uid=conversation.conversation_uid,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )
    return success_response(data=response_data, message="会话创建成功")


@conversation_router.get(
    "",
    response_model=StandardResponse[ConversationListResponse],
    summary="获取会话列表",
)
async def list_conversations(
    convo_service: ConversationService = Depends(get_conversation_service),
) -> StandardResponse:
    """获取所有未删除的会话列表"""
    conversations = await convo_service.list_conversations()
    items = [
        ConversationResponse(
            conversation_uid=conv.conversation_uid,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )
        for conv in conversations
    ]
    response_data = ConversationListResponse(items=items)
    return success_response(data=response_data)


@conversation_router.get(
    "/{conversation_uid}",
    response_model=StandardResponse[ConversationResponse],
    summary="获取会话详情",
)
async def get_conversation(
    conversation_uid: str,
    convo_service: ConversationService = Depends(get_conversation_service),
) -> StandardResponse:
    """根据 conversation_uid 获取会话详情"""
    conversation = await convo_service.get_by_uid(conversation_uid)
    if conversation is None:
        raise HTTPException(status_code=404, detail=f"会话不存在: {conversation_uid}")

    response_data = ConversationResponse(
        conversation_uid=conversation.conversation_uid,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )
    return success_response(data=response_data)


@conversation_router.delete(
    "/{conversation_uid}",
    response_model=StandardResponse,
    summary="删除会话",
)
async def delete_conversation(
    conversation_uid: str,
    convo_service: ConversationService = Depends(get_conversation_service),
) -> StandardResponse:
    """软删除会话"""
    deleted = await convo_service.delete_conversation(conversation_uid)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"会话不存在: {conversation_uid}")

    return success_response(message=f"会话 {conversation_uid} 已成功删除")


# ========== 聊天任务路由 ==========

chat_router = APIRouter(prefix="/chat", tags=["chat"])


@chat_router.post(
    "/completion",
    response_model=StandardResponse[ChatTaskResponse],
    summary="发送新消息",
)
async def chat_completion(
    req: ChatRequest,
    chat_service: Orchestrator = Depends(get_chat_service),
) -> StandardResponse:
    """发送新消息，启动新的聊天任务"""
    task_id = await chat_service.execute_chat_task(req)
    return success_response(
        data=ChatTaskResponse(
            task_id=task_id,
            conversation_uid=req.conversation_uid,
            status=TaskStatus.PENDING.value,
        )
    )


@chat_router.post(
    "/resume",
    response_model=StandardResponse[ChatTaskResponse],
    summary="恢复等待用户输入的任务",
)
async def resume_task(
    req: ResumeRequest,
    chat_service: Orchestrator = Depends(get_chat_service),
    task_service: TaskApplicationService = Depends(get_task_application_service),
) -> StandardResponse:
    """恢复等待用户输入的任务

    当任务因ask_user工具而暂停时，使用此接口提供用户输入并恢复任务。
    """
    # 查找等待用户输入的任务
    waiting_task = await task_service.get_waiting_task(req.conversation_uid)
    if not waiting_task:
        return error_response(
            500,
            data=ChatTaskResponse(
                task_id="", conversation_uid=req.conversation_uid, status="not_found"
            ),
            message="该会话没有等待用户输入的任务",
        )

    task_id = waiting_task.task_id
    # 后台执行恢复任务
    asyncio.create_task(chat_service.resume_task(task_id, req.message))
    return success_response(
        data=ChatTaskResponse(
            task_id=task_id,
            conversation_uid=req.conversation_uid,
            status=TaskStatus.RUNNING.value,
        )
    )


@chat_router.get(
    "/history/{conversation_uid}",
    response_model=StandardResponse[HistoryResponse],
    summary="获取会话历史",
)
async def get_history(
    conversation_uid: str,
    event_service: EventService = Depends(get_event_service_with_db),
    db=Depends(get_async_session),
) -> StandardResponse:
    """获取会话历史（仅返回内容事件）"""
    events = await event_service.get_events_by_conversation(
        db, conversation_uid, limit=10000
    )

    content_events = [
        HistoryEventItem(
            event_type=e["event_type"],
            event_data=e["event_data"],
            event_timestamp=e["event_timestamp"],
        )
        for e in events
        if e["event_type"].startswith("content.")
    ]

    return success_response(
        data=HistoryResponse(conversation_uid=conversation_uid, events=content_events)
    )


@chat_router.get(
    "/usage/{conversation_uid}",
    response_model=StandardResponse[UsageResponse],
    summary="获取会话 Token 用量",
)
async def get_usage(conversation_uid: str) -> StandardResponse:
    """获取会话累计 Token 用量"""
    session_total = await UsageService.get_session_total(conversation_uid)
    return success_response(
        data=UsageResponse(
            session_total=session_total,
            context_limit=262144,  # TODO: 从模型配置读取 (qwen3-max: 256K)
        )
    )


# 兼容旧的 router 名称
router = conversation_router
