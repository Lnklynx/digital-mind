"""WebSocket 应用服务层"""
from src.websocket.application.connection_service import ConnectionService
from src.websocket.application.message_router import MessageRouter


# 延迟导入以避免循环依赖
def __getattr__(name):
    if name == 'MessageRouter':
        from .message_router import MessageRouter
        return MessageRouter
    elif name == 'ConnectionService':
        from .connection_service import ConnectionService
        return ConnectionService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "MessageRouter",
    "ConnectionService",
]
