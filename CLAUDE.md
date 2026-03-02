# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

Digital Mind 是一个基于 DDD 架构的 AI Agent 智能对话系统，支持多轮对话、文档理解、知识库管理和工具调用。

## 常用命令

```bash
# 启动开发服务器
python -m uvicorn app:app --reload --port 8088

# 运行测试
pytest
pytest tests/path/to/test.py -v              # 单个测试文件
pytest tests/path/to/test.py::test_func -v   # 单个测试函数

# 语法检查
python -m py_compile src/path/to/file.py

# 安装依赖
uv sync                    # 使用 uv（推荐）
pip install -e ".[dev]"    # 使用 pip
```

## 架构

### 分层结构

```
_interfaces (API 层) → 应用层 (各模块) → agent_core (核心) → _infrastructure (基础设施) → _shared (共享内核)
```

### 核心模块

| 模块                | 职责                                   |
|-------------------|--------------------------------------|
| `agent_core`      | ReAct Agent 执行引擎、工具系统、长期记忆、上下文管理     |
| `conversation`    | 会话/消息/任务管理、聊天编排（核心协调者）               |
| `knowledge`       | 知识库管理、文档存储、向量检索                      |
| `sandbox`         | 隔离代码执行环境（Docker/本地进程）                |
| `_infrastructure` | 数据库、LLM、向量化、事件总线、对象存储、WebSocket      |
| `_shared`         | 共享领域类型（ChatMessage, TokenUsage）、工具函数 |

### 导入约定

```python
# agent_core 和 _shared 没有顶层导出，直接从子模块导入
from src.agent_core.agent import ReactAgent
from src.agent_core.tools import ToolRegistry, BaseTool
from src._shared.domain import ChatMessage, TokenUsage

# conversation 有顶层导出
from src.conversation import Task, TaskStatus, convo_service, chat_service
```

## DDD 实践要点

- **值对象**：职责单一，在 `__post_init__` 中验证，验证失败抛 ValueError
- **DTO vs 领域对象**：明确区分，应用层不创建"待填充"的领域对象
- **数据流**：ExtractedEntity → EntityInfo → 创建实体 → EntityLink

## 关键文件

- `app.py` - FastAPI 应用入口和生命周期管理
- `MODULE_INDEX.md` - 模块索引和依赖关系图
- `src/*/README.md` - 各模块详细文档
