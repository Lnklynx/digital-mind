"""WebSocket 连接实体"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Optional
import time


class ConnectionState(str, Enum):
    """连接状态"""
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"


@dataclass
class Connection:
    """WebSocket连接实体
    
    表示一个WebSocket连接，管理其生命周期和订阅状态。
    一个连接同一时刻只能订阅一个会话。
    """
    connection_id: str
    user_id: int
    device_id: Optional[str] = None
    state: ConnectionState = ConnectionState.CONNECTING
    subscription: Optional[str] = None  # 当前订阅的conversation_uid
    created_at: float = field(default_factory=time.time)
    last_heartbeat: float = field(default_factory=time.time)
    
    def connect(self) -> None:
        """标记连接已建立"""
        self.state = ConnectionState.CONNECTED
        self.last_heartbeat = time.time()
    
    def disconnect(self) -> None:
        """标记连接已断开"""
        self.state = ConnectionState.DISCONNECTED
        self.subscription = None
    
    def subscribe(self, conversation_uid: str) -> Optional[str]:
        """订阅会话
        
        Returns:
            之前订阅的conversation_uid（如果有），用于取消旧订阅
        """
        old_subscription = self.subscription
        self.subscription = conversation_uid
        return old_subscription
    
    def unsubscribe(self) -> Optional[str]:
        """取消订阅
        
        Returns:
            被取消的conversation_uid
        """
        old_subscription = self.subscription
        self.subscription = None
        return old_subscription
    
    def update_heartbeat(self) -> None:
        """更新心跳时间"""
        self.last_heartbeat = time.time()
    
    def is_heartbeat_timeout(self, timeout_seconds: float = 45.0) -> bool:
        """检查心跳是否超时"""
        return time.time() - self.last_heartbeat > timeout_seconds
    
    def is_subscribed_to(self, conversation_uid: str) -> bool:
        """检查是否订阅了指定会话"""
        return self.subscription == conversation_uid
    
    def to_dict(self) -> dict:
        """转换为字典（用于Redis存储）"""
        return {
            "connection_id": self.connection_id,
            "user_id": self.user_id,
            "device_id": self.device_id or "",
            "state": self.state.value,
            "subscription": self.subscription or "",
            "created_at": str(self.created_at),
            "last_heartbeat": str(self.last_heartbeat),
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Connection":
        """从字典创建（用于Redis恢复）"""
        return cls(
            connection_id=data["connection_id"],
            user_id=int(data["user_id"]),
            device_id=data.get("device_id") or None,
            state=ConnectionState(data.get("state", "connected")),
            subscription=data.get("subscription") or None,
            created_at=float(data.get("created_at", time.time())),
            last_heartbeat=float(data.get("last_heartbeat", time.time())),
        )
