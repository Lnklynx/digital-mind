from fastapi import APIRouter, Depends, HTTPException

from src._interfaces.api.dependencies import get_conversation_service
from src._interfaces.api.schemas.request import (
    ConversationCreateRequest,
    ConversationResponse,
    ConversationListResponse,
)
from src._shared.kernel.responses import StandardResponse, success_response
from src.conversation import ConversationService

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post(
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


@router.get(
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


@router.get(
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


@router.delete(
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
