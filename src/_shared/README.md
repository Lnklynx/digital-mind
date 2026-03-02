# _shared 模块（共享内核）

> **类型**：共享内核
> **最后更新**：2026-02-04

## 概述

_shared 模块是共享内核（Shared Kernel），包含跨界限上下文共享的核心组件和工具。它提供了所有模块都需要的基础类型、工具函数、异常处理等。

## 职责

- **共享领域类型**：ChatMessage, TokenUsage 等跨模块使用的领域类型
- **HTTP 响应**：统一的 HTTP 响应格式和错误码
- **异常处理**：统一的异常类和错误处理
- **工具函数**：日志、序列化、时间处理等通用工具
- **追踪装饰器**：性能追踪和监控

**边界**：只包含真正需要跨模块共享的内容，避免成为"大杂烩"。

## 架构
、
### 子模块结构

```
_shared/
├── domain/                # 共享领域类型
│   ├── chat_message.py   # ChatMessage
│   ├── token_usage.py    # TokenUsage
│   └── value_objects.py  # 其他值对象
├── kernel/                # 核心组件
│   ├── http.py           # HTTP 响应
│   ├── exceptions.py     # 异常类
│   └── error_codes.py    # 错误码
├── utils/                 # 工具函数
│   ├── logger.py         # 日志工具
│   ├── serializer.py     # 序列化工具
│   └── time_utils.py     # 时间工具
└── tracing/               # 追踪装饰器
    └── decorators.py     # 性能追踪装饰器
```

### 关键组件

#### Domain（共享领域类型）

**核心类**：
- `ChatMessage`：聊天消息（跨模块使用）
  - 属性：role, content, timestamp, metadata
  - 用途：在 conversation, agent_core, _infrastructure.llm 之间传递

- `TokenUsage`：Token 使用量
  - 属性：prompt_tokens, completion_tokens, total_tokens
  - 用途：在 usage, agent_core, _infrastructure.llm 之间传递

#### Kernel（核心组件）

**HTTP 响应**：
- `HTTPResponse`：统一的 HTTP 响应格式
- `ErrorCode`：错误码枚举
- `APIException`：API 异常基类

**异常类**：
- `DomainException`：领域异常基类
- `ValidationException`：验证异常
- `NotFoundException`：未找到异常
- `UnauthorizedException`：未授权异常

#### Utils（工具函数）

**日志工具**：
- `get_logger(name)`：获取日志记录器
- `log_execution_time()`：记录执行时间装饰器

**序列化工具**：
- `to_json(obj)`：对象转 JSON
- `from_json(json_str, cls)`：JSON 转对象

**时间工具**：
- `now()`：获取当前时间（UTC）
- `format_datetime(dt)`：格式化时间

#### Tracing（追踪装饰器）

**装饰器**：
- `@trace_execution`：追踪函数执行时间
- `@trace_async`：追踪异步函数执行时间

## 公开 API

```python
# 注意：_shared 没有顶层导出，请直接从子模块导入

# 共享领域类型
from src._shared.domain import ChatMessage, TokenUsage

# HTTP 响应和异常
from src._shared.kernel import (
    HTTPResponse,
    ErrorCode,
    APIException,
    DomainException,
    ValidationException,
    NotFoundException,
)

# 工具函数
from src._shared.utils import (
    get_logger,
    log_execution_time,
    to_json,
    from_json,
    now,
)

# 追踪装饰器
from src._shared.tracing import trace_execution, trace_async
```

## 依赖关系

### 内部依赖
- 无（共享内核不依赖其他模块）

### 外部依赖
- `pydantic`：数据验证
- `loguru`：日志库

## 使用示例

### 共享领域类型

```python
from src._shared.domain import ChatMessage, TokenUsage

# 创建消息
message = ChatMessage(
    role="user",
    content="Hello!",
    timestamp=now(),
)

# 创建 Token 使用量
usage = TokenUsage(
    prompt_tokens=10,
    completion_tokens=20,
    total_tokens=30,
)
```

### 异常处理

```python
from src._shared.kernel import ValidationException, ErrorCode

# 抛出验证异常
if not user_id:
    raise ValidationException(
        message="User ID is required",
        error_code=ErrorCode.INVALID_PARAMETER,
    )
```

### 日志工具

```python
from src._shared.utils import get_logger, log_execution_time

logger = get_logger(__name__)

@log_execution_time()
async def my_function():
    logger.info("Doing something...")
    # ...
```

### 追踪装饰器

```python
from src._shared.tracing import trace_async

@trace_async
async def expensive_operation():
    # 自动追踪执行时间
    # ...
```

## 配置

环境变量：
- `LOG_LEVEL`：日志级别（DEBUG, INFO, WARNING, ERROR），默认 INFO
- `LOG_FORMAT`：日志格式，默认 JSON

## 设计决策

### 什么应该放在共享内核？

**应该放入**：
- ✅ 跨多个模块使用的领域类型（如 ChatMessage）
- ✅ 统一的异常和错误处理
- ✅ 通用的工具函数

**不应该放入**：
- ❌ 只在单个模块使用的类型
- ❌ 业务逻辑
- ❌ 技术基础设施（应该放在 _infrastructure）

### 为什么不做顶层导出？

- 避免循环依赖
- 明确依赖关系
- 减少命名冲突

## 相关文档

- [MODULE_INDEX.md](../../docs/MODULE_INDEX.md)
- [DDD_PRACTICE_GUIDE.md](../../DDD_PRACTICE_GUIDE.md)

## 待完善

- [ ] 添加更多通用值对象
- [ ] 完善异常体系
- [ ] 添加性能监控集成
- [ ] 优化日志格式和输出
