"""WebSocket 消息协议定义"""

import typing
from enum import Enum


# ========== 客户端消息类型 ==========
class ClientMessageType(str, Enum):
    """客户端发送的消息类型"""
    SUBSCRIBE = "subscribe"
    PING = "ping"
    CHAT_SEND = "chat.send"
    CHAT_RESUME = "chat.resume"
    CHAT_CANCEL = "chat.cancel"


# ========== 服务端消息类型 ==========
class ServerMessageType(str, Enum):
    """服务端发送的消息类型"""
    CONNECTED = "connected"
    SUBSCRIBED = "subscribed"
    PONG = "pong"
    TASK_EVENT = "task.event"
    ERROR = "error"


# ========== 错误码 ==========
class ErrorCode(str, Enum):
    """错误码"""
    INVALID_MESSAGE = "INVALID_MESSAGE"
    INVALID_MESSAGE_TYPE = "INVALID_MESSAGE_TYPE"
    CONVERSATION_NOT_FOUND = "CONVERSATION_NOT_FOUND"
    NOT_SUBSCRIBED = "NOT_SUBSCRIBED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


# ========== 消息结构定义 ==========
class SubscribePayload(typing.TypedDict):
    """subscribe消息的payload"""
    conversation_id: str


class ChatSendPayload(typing.TypedDict, total=False):
    """chat.send消息的payload"""
    conversation_id: str
    message: str
    scope: typing.Optional[dict]
    resource_ids: typing.Optional[list[str]]
    agent_id: typing.Optional[str]


class ChatResumePayload(typing.TypedDict):
    """chat.resume消息的payload"""
    conversation_id: str
    message: str


class ChatCancelPayload(typing.TypedDict, total=False):
    """chat.cancel消息的payload"""
    conversation_id: str
    task_id: str
    reason: typing.Optional[str]


class ErrorPayload(typing.TypedDict, total=False):
    """error消息的payload"""
    code: str
    message: str
    ref_type: typing.Optional[str]
    ref_id: typing.Optional[str]


# ========== 消息构建辅助函数 ==========
def build_connected_message(connection_id: str) -> dict:
    """构建connected消息"""
    return {
        "type": ServerMessageType.CONNECTED.value,
        "payload": {
            "connection_id": connection_id
        }
    }


def build_subscribed_message(conversation_id: str) -> dict:
    """构建subscribed消息"""
    return {
        "type": ServerMessageType.SUBSCRIBED.value,
        "payload": {
            "conversation_id": conversation_id
        }
    }


def build_pong_message() -> dict:
    """构建pong消息"""
    return {
        "type": ServerMessageType.PONG.value,
        "payload": {}
    }


def build_error_message(
        code: ErrorCode | str,
        message: str,
        ref_type: typing.Optional[str] = None,
        ref_id: typing.Optional[str] = None
) -> dict:
    """构建error消息"""
    payload: ErrorPayload = {
        "code": code.value if isinstance(code, ErrorCode) else code,
        "message": message
    }
    if ref_type:
        payload["ref_type"] = ref_type
    if ref_id:
        payload["ref_id"] = ref_id

    return {
        "type": ServerMessageType.ERROR.value,
        "payload": payload
    }
