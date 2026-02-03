# Digital Mind - AI Agent 智能对话系统

基于 DDD（领域驱动设计）架构的智能 AI Agent 系统，专注于文档理解和多轮对话问答。

## 功能特性

- **多轮对话**: 支持上下文感知的连续对话，自动管理对话历史
- **文档理解**: 支持 PDF、DOCX、TXT 等格式文档的解析和语义检索
- **知识库管理**: 基于向量数据库的知识存储和检索
- **长期记忆**: 智能记忆提取、存储和检索，支持置信度衰减
- **工具调用**: 可扩展的工具系统，支持网络搜索、知识库检索等
- **上下文压缩**: 智能上下文管理，自动压缩历史对话
- **实时事件流**: 基于 SSE 的实时状态推送

## 技术栈

| 类别    | 技术                               |
|-------|----------------------------------|
| 后端框架  | FastAPI + Uvicorn                |
| 数据库   | PostgreSQL (SQLModel/SQLAlchemy) |
| 向量数据库 | ChromaDB                         |
| LLM   | OpenAI / Qwen (通义千问) / Ollama    |
| AI 框架 | LangChain                        |
| 对象存储  | MinIO                            |
| 缓存    | Redis                            |
| 嵌入模型  | Sentence Transformers            |

## 架构设计

项目采用 DDD 四层架构：

```
┌─────────────────────┐
│   Interface Layer   │  API路由、HTTP处理、DTO转换
├─────────────────────┤
│  Application Layer  │  用例编排、事务控制
├─────────────────────┤
│    Domain Layer     │  业务逻辑、领域模型、领域服务
├─────────────────────┤
│ Infrastructure Layer│  数据库、缓存、外部API
└─────────────────────┘
```

### 核心限界上下文

- **agent**: Agent 核心执行逻辑 (ReAct 模式)
- **chat**: 聊天编排和任务生命周期管理
- **conversation**: 会话和消息管理
- **context**: 上下文窗口和压缩管理
- **memory**: 长期记忆系统
- **knowledge**: 知识库管理
- **tools**: 工具系统
- **llm**: LLM 客户端管理

## 快速开始

### 环境要求

- Python 3.10+
- PostgreSQL 14+
- Redis 6+
- MinIO (可选)

### 安装

```bash
# 克隆项目
git clone <repository-url>
cd digital-mind

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/macOS
# venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 配置

创建 `.env` 文件：

```env
# 数据库
DATABASE_URL=postgresql://user:password@localhost:5432/digital_mind

# LLM 配置
LLM_PROVIDER=openai
LLM_MODEL=gpt-4
OPENAI_API_KEY=your-api-key

# 向量数据库
VECTOR_STORE_TYPE=chromadb
CHROMA_PERSIST_DIRECTORY=./chroma_data

# MinIO (可选)
MINIO_ENDPOINT=localhost:9000
MINIO_ACCESS_KEY=minioadmin
MINIO_SECRET_KEY=minioadmin

# 沙箱工作区挂载（可选，需沙箱镜像内支持 FUSE/rclone/s3fs）
SANDBOX_WORKSPACE_MOUNT_ENABLED=false
# 示例（rclone）：使用 $conversation_id / $workspace_path 占位符
# SANDBOX_WORKSPACE_MOUNT_COMMAND=rclone mount :s3,provider=Minio,endpoint=$MINIO_ENDPOINT,access_key_id=$MINIO_ACCESS_KEY,secret_access_key=$MINIO_SECRET_KEY:/$MINIO_BUCKET/workspaces/$conversation_id $workspace_path --daemon
# SANDBOX_WORKSPACE_UNMOUNT_COMMAND=fusermount -u $workspace_path
# SANDBOX_WORKSPACE_MOUNT_CHECK_COMMAND=mountpoint -q $workspace_path

# Redis
REDIS_URL=redis://localhost:6379
```

### 启动服务

```bash
# 开发模式
python -m uvicorn app:app --reload --port 8000

# 生产模式
python -m uvicorn app:app --host 0.0.0.0 --port 8000
```

## API 接口

### 聊天

```bash
# 发送消息
POST /api/chat
{
  "conversation_id": "uuid",
  "message": "你好"
}

# SSE 事件流
GET /api/sse/{task_id}
```

### 会话管理

```bash
# 创建会话
POST /api/conversations

# 获取会话列表
GET /api/conversations

# 获取会话消息
GET /api/conversations/{id}/messages
```

### 知识库

```bash
# 创建知识库
POST /api/knowledge-bases

# 上传文档
POST /api/knowledge-bases/{id}/documents

# 搜索知识库
POST /api/knowledge-bases/{id}/search
```

## 项目结构

```
src/
├── agent/              # Agent 核心执行
│   ├── domain/         # 领域模型
│   └── application/    # 应用服务
├── chat/               # 聊天编排
├── conversation/       # 会话管理
├── context/            # 上下文管理
│   ├── domain/         # ContextWindow 聚合根
│   └── application/    # 压缩服务
├── memory/             # 记忆系统
│   ├── domain/         # Memory 聚合根
│   └── application/    # 记忆服务
├── knowledge/          # 知识库
├── tools/              # 工具系统
│   ├── builtin/        # 内置工具
│   └── adapters/       # 工具适配器
├── llm/                # LLM 客户端
├── event/              # 事件系统
├── infrastructure/     # 基础设施
│   ├── database/       # 数据库模型
│   └── repositories/   # 仓储实现
└── config.py           # 配置管理
```

## 核心概念

### Agent 执行流程

```
用户消息 → 上下文构建 → Agent 执行 (ReAct) → 工具调用 → 生成回复 → 记忆提取
```

### 上下文管理

- Token 预算: 40000 tokens
- 压缩阈值: 使用率 > 80%
- 轮次窗口: 保留最近 6 轮

### 记忆类型

| 类型          | 说明   |
|-------------|------|
| world       | 世界知识 |
| experience  | 经验   |
| opinion     | 观点   |
| observation | 观察   |

### 内置工具

- `web_search`: 网络搜索
- `web_fetch`: 网页抓取
- `kb_search`: 知识库检索
- `save_to_kb`: 保存到知识库
- `context_retrieve`: 上下文检索
- `ask_user`: 询问用户

## 开发指南

详细的 DDD 实践指南请参考 [DDD_PRACTICE_GUIDE.md](./DDD_PRACTICE_GUIDE.md)

### 设计文档

- [沙箱文件系统持久化方案](./docs/sandbox-filesystem-design.md) - JuiceFS 集成方案设计（待实现）

### 添加新工具

1. 在 `src/tools/builtin/` 创建工具类
2. 实现 `Tool` 接口
3. 在 `ToolRegistry` 中注册

### 添加新的 LLM 提供商

1. 在 `src/llm/providers/` 创建提供商类
2. 实现消息转换器
3. 在配置中添加提供商选项

## License

MIT
