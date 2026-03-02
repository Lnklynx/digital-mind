# AGENTS.md - 智能代理编码指南

本文档为在 Digital Mind 代码库中工作的 AI 代理提供编码指导。

## 构建、代码检查和测试命令

### 开发服务器

```bash
# 启动开发服务器
python -m uvicorn app:app --reload --port 8088
```

### 运行测试

```bash
# 运行所有测试
pytest

# 运行单个测试文件
pytest tests/path/to/test.py -v

# 运行单个测试函数
pytest tests/path/to/test.py::test_function_name -v

# 带覆盖率运行
pytest --cov=src --cov-report=html
```

### 语法检查

```bash
python -m py_compile src/path/to/file.py
```

### 依赖管理

```bash
uv sync                    # 使用 uv（推荐）
pip install -e ".[dev]"   # 使用 pip
```

---

## 代码风格指南

### 项目架构

DDD 四层架构：

```
_interfaces (API层) → 应用层 → agent_core (核心) → _infrastructure (基础设施) → _shared (共享内核)
```

- **_shared**：共享类型和工具（ChatMessage、TokenUsage）
- **_infrastructure**：技术基础设施（数据库、LLM、存储、事件）
- **agent_core**：Agent 执行引擎（ReAct、工具、记忆、上下文）
- **conversation**：会话、消息、任务管理 - 核心协调器

### 导入约定

```python
# agent_core 和 _shared - 直接从子模块导入
from src.agent_core.agent import ReactAgent
from src.agent_core.tools import ToolRegistry, BaseTool
from src._shared.domain import ChatMessage, TokenUsage

# conversation - 有顶层导出
from src.conversation import Task, TaskStatus, convo_service, chat_service

# 基础设施组件
from src._infrastructure.llm import LLMRequest, LLMResponse
from src._infrastructure.database import Base

# 使用 TYPE_CHECKING 避免循环导入
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.resource import Resource
```

### 类型提示

- 使用 Python 3.10+ 联合语法：`str | None`（不用 `Optional[str]`）
- 使用 `tuple` 代替 `list` 表示不可变序列
- 使用 `TYPE_CHECKING` 块处理仅用于类型提示的导入

```python
# 推荐写法
messages: tuple
last_response: "LLMResponse | None" = None
```

### 命名约定

| 类型    | 约定               | 示例                          |
|-------|------------------|-----------------------------|
| 类     | PascalCase       | `AgentResult`、`ChatMessage` |
| 函数/变量 | snake_case       | `get_logger()`、`task_id`    |
| 常量    | UPPER_SNAKE_CASE | `MAX_ITERATIONS = 10`       |
| 私有方法  | _snake_case      | `_execute_agent_core()`     |

### 值对象（不可变）

使用 `dataclass(frozen=True)` 定义值对象：

```python
@dataclass(frozen=True)
class ExecutionState:
    messages: tuple
    iteration: int
    is_completed: bool
    last_response: "LLMResponse | None" = None
```

### 实体验证

在 `__post_init__` 中使用 `ValueError` 进行验证：

```python
@dataclass
class Memory:
    content: str
    confidence: float

    def __post_init__(self):
        if not self.content:
            raise ValueError("记忆内容不能为空")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"置信度必须在0.0~1.0之间: {self.confidence}")
```

### 自定义异常

```python
# src/_shared/kernel/exceptions.py
class BaseAppException(Exception):
    def __init__(self, error_code: ErrorCode, message: str = "", detail: Any = None):
        self.error_code = error_code
        self.message = message or str(error_code)
        self.detail = detail
        super().__init__(self.message)


class ValidationError(BaseAppException): pass


class ResourceNotFoundError(BaseAppException): pass
```

### 错误处理

- 使用 `ValueError` 进行验证错误
- 使用自定义 `BaseAppException` 子类处理业务逻辑错误

```python
if not task:
    raise ValueError(f"任务不存在: {task_id}")
if task.status != TaskStatus.WAITING_USER:
    raise ValueError(f"任务状态不正确: {task.status}")
```

### 日志

```python
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)
logger.info("Orchestrator初始化完成")
```

### 异步编程

- 所有 FastAPI 路由处理器使用 `async def`
- 使用 `asyncio.create_task()` 执行"发射后不管"的后台任务
- 在函数内部导入异步依赖以避免循环导入

### 数据库模型

使用 SQLModel：

```python
from sqlmodel import Field, SQLModel
from src._infrastructure.database import Base


class Conversation(SQLModel, table=True):
    __tablename__ = "conversations"
    id: str | None = Field(default=None, primary_key=True)
    title: str
    user_id: str
```

---

## 关键文件

| 文件                | 用途                  |
|-------------------|---------------------|
| `app.py`          | FastAPI 应用入口和生命周期管理 |
| `CLAUDE.md`       | Claude 专用指导         |
| `MODULE_INDEX.md` | 模块依赖关系图             |
| `src/*/README.md` | 各模块详细文档             |

---

## 其他说明

- 使用 `src.*` 绝对导入 - 避免相对导入
- 保持领域逻辑纯净；副作用应放在基础设施层
- 在 `__post_init__` 中尽早验证
- 每个文件一个类（领域对象推荐）
- 使用 Google 风格文档字符串
