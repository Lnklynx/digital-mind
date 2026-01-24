"""WebSocket 模块 - 通信基础设施

职责：实时通信（多用户、多连接、多会话订阅）

定位：通信基础设施，将任务执行事件实时推送给客户端。
与 Event 模块配合，形成完整的实时通信方案。

架构：
- domain/: 领域层（Connection 实体）
- application/: 应用层（WebSocketHandler 消息处理和路由）
- infrastructure/: 基础设施层（WebSocketManager 连接管理、WebSocketSubscriber 事件转发）
- api/: API 层（FastAPI WebSocket 端点）

关键设计：
- 一个连接同一时刻只能订阅一个会话
- 纯内存实现，适合单机部署
- 通过 EventBus 解耦，支持事件驱动
- 支持心跳和超时清理
"""

# Domain exports
from .domain import Connection, ConnectionState

# Application exports
from .application import WebSocketHandler

# Infrastructure exports
from .infrastructure import WebSocketManager, WebSocketSubscriber

__all__ = [
    # Domain
    "Connection",
    "ConnectionState",
    # Application
    "WebSocketHandler",
    # Infrastructure
    "WebSocketManager",
    "WebSocketSubscriber",
]
