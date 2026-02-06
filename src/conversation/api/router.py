"""Conversation API 路由

包含：
- 会话 CRUD（/conversations）
- 聊天任务（/chat）
"""

from fastapi import APIRouter, Depends, HTTPException

from src._infrastructure import event_service
from src._interfaces.api.dependencies import (
    get_async_session,
)
from src._interfaces.api.schemas.request import (
    ConversationCreateRequest,
    ConversationListResponse,
    ConversationResponse,
    HistoryEventItem,
    HistoryResponse,
    UsageResponse,
)
from src._shared.kernel.responses import (
    StandardResponse,
    success_response,
)
from src._shared.utils.logger import get_logger
from src.conversation.application.conversation_service import convo_service
from src.usage.application.usage_service import usage_service

logger = get_logger(__name__)

# ========== 会话管理路由 ==========

router = APIRouter(prefix="/conversations", tags=["conversations"])

@router.post("",
             response_model=StandardResponse[ConversationResponse],
             summary="创建会话",
             )
async def create_conversation(
        req: ConversationCreateRequest,
) -> StandardResponse:
    """创建新会话"""
    conversation = await convo_service.create(title=req.title)

    response_data = ConversationResponse(
        conversation_id=conversation.conversation_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )
    return success_response(data=response_data, message="会话创建成功")


@router.get(
    "",
    response_model=StandardResponse[ConversationListResponse],
    summary="获取会话列表",
)
async def list_conversations(
) -> StandardResponse:
    """获取所有未删除的会话列表"""
    conversations = await convo_service.list_conversations()
    items = [
        ConversationResponse(
            conversation_id=conv.conversation_id,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        )
        for conv in conversations
    ]
    response_data = ConversationListResponse(items=items)
    return success_response(data=response_data)


@router.get(
    "/{conversation_id}",
    response_model=StandardResponse[ConversationResponse],
    summary="获取会话详情",
)
async def get_conversation(
        conversation_id: str,
) -> StandardResponse:
    """根据 conversation_id 获取会话详情"""
    conversation = await convo_service.get_by_id(conversation_id)
    if conversation is None:
        raise HTTPException(status_code=404, detail=f"会话不存在: {conversation_id}")

    response_data = ConversationResponse(
        conversation_id=conversation.conversation_id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )
    return success_response(data=response_data)

@router.delete(
    "/{conversation_id}",
    response_model=StandardResponse,
    summary="删除会话",
)
async def delete_conversation(conversation_id: str, ) -> StandardResponse:
    """软删除会话"""
    deleted = await convo_service.delete_conversation(conversation_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"会话不存在: {conversation_id}")

    return success_response(message=f"会话 {conversation_id} 已成功删除")


@router.get(
    "/history/{conversation_id}",
    response_model=StandardResponse[HistoryResponse],
    summary="获取会话历史",
)
async def get_history(conversation_id: str,
                      db=Depends(get_async_session),
                      ) -> StandardResponse:
    """获取会话历史（仅返回内容事件）"""
    events = await event_service.get_events_by_conversation(
        db, conversation_id, limit=10000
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
        data=HistoryResponse(conversation_id=conversation_id, events=content_events)
    )


@router.get(
    "/usage/{conversation_id}",
    response_model=StandardResponse[UsageResponse],
    summary="获取会话 Token 用量",
)
async def get_usage(conversation_id: str) -> StandardResponse:
    """获取会话当前上下文用量"""
    context_current = await usage_service.get_context_usage(conversation_id)
    return success_response(
        data=UsageResponse(
            context_current=context_current,
            context_limit=262144,  # TODO: 从模型配置读取 (qwen3-max: 256K)
        )
    )
