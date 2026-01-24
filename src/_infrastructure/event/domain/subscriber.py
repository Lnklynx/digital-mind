"""EventSubscriber: 事件订阅者协议

定义事件订阅者的标准行为：
- 可选指定订阅的事件类型
- 标准的生命周期方法
- 统一的事件处理接口
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Set, Optional

from src._infrastructure.event.domain.events import TaskEvent


class EventSubscriber(ABC):
    """事件订阅者抽象基类
    
    所有事件订阅者都应继承此类并实现 handle_event 方法。
    可通过 event_types 指定只订阅特定类型的事件。
    """

    @property
    def event_types(self) -> Optional[Set[str]]:
        """订阅的事件类型集合
        
        Returns:
            Set[str]: 订阅的事件类型集合，如 {"status.task.started", "content.message.final"}
            None: 表示订阅所有事件
        """
        return None

    def should_handle(self, event: TaskEvent) -> bool:
        """判断是否应该处理该事件
        
        Args:
            event: 待判断的事件
            
        Returns:
            bool: 如果应该处理返回 True
        """
        if self.event_types is None:
            return True
        return event.event_type in self.event_types

    @abstractmethod
    async def handle_event(self, event: TaskEvent) -> None:
        """处理事件的核心方法
        
        Args:
            event: 要处理的事件
        """
        ...

    def start(self) -> None:
        """启动订阅者，注册到 EventBus
        
        子类可重写此方法添加初始化逻辑。
        默认实现会自动注册到全局 EventBus。
        """
        from src._infrastructure.event.infrastructure import event_bus
        event_bus.register_subscriber(self)

    def shutdown(self) -> None:
        """关闭订阅者，清理资源
        
        子类可重写此方法添加清理逻辑。
        """
        pass
