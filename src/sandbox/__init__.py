"""沙箱模块

提供沙箱执行服务，支持在隔离环境中安全执行代码。

## 快速使用

```python
from src.sandbox import get_sandbox_manager, shutdown_sandbox

# 获取全局沙箱管理器（懒加载）
manager = await get_sandbox_manager()

# 执行命令
result = await manager.execute_in_session(
    conversation_id="conv-123",
    command="python script.py",
)

# 关闭服务
await shutdown_sandbox()
```

## 公共 API

- `get_sandbox_manager()`: 获取全局沙箱管理器实例
- `shutdown_sandbox()`: 关闭沙箱服务
- `SandboxApplicationService`: 沙箱应用服务类（用于类型提示）
- `SandboxMode`: 沙箱执行模式枚举
- `ExecutionResult`: 执行结果值对象

## 内部模块

如需访问内部实现，请直接导入子模块：
- `src.sandbox.domain`: 领域层（实体、值对象、领域服务）
- `src.sandbox.application`: 应用层
- `src.sandbox.infrastructure`: 基础设施层
"""

# 公共 API - 服务获取
from .infrastructure.composition_root import (
    get_sandbox_manager,
    shutdown_sandbox_manager as shutdown_sandbox,
)

# 公共 API - 类型
from .application import SandboxApplicationService
from src.sandbox.domain.value_objects.value_objects import SandboxMode, ExecutionResult

__all__ = [
    # 服务获取
    "get_sandbox_manager",
    "shutdown_sandbox",
    # 类型（用于类型提示）
    "SandboxApplicationService",
    "SandboxMode",
    "ExecutionResult",
]
