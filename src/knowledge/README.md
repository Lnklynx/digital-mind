# Knowledge 模块

> **类型**：核心域
> **最后更新**：2026-02-04

## 概述

Knowledge 模块负责知识库管理、文档存储、向量检索。它提供了文档的上传、分块、向量化、检索等功能，是 RAG（Retrieval-Augmented Generation）的核心实现。

## 职责

- **知识库管理**：创建、查询、更新知识库
- **文档管理**：上传、分块、向量化文档
- **向量检索**：基于语义相似度检索相关文档
- **检索策略**：支持多种检索策略（向量检索、关键词检索、混合检索）

**边界**：本模块不处理文档的解析（由外部库负责），也不处理 LLM 的调用（由 agent_core 负责）。

## 架构

### DDD 层次

```
knowledge/
├── domain/                      # 领域层
│   ├── knowledge_base.py       # KnowledgeBase 聚合根
│   ├── document.py             # Document 实体
│   ├── chunk.py                # DocumentChunk 值对象
│   └── repositories/
│       └── kb_repo.py          # KnowledgeBaseRepository 接口
├── application/                 # 应用层
│   └── kb_service.py           # KnowledgeBaseService
├── infrastructure/              # 基础设施层
│   ├── persistence/
│   │   └── kb_repo_impl.py     # 仓储实现
│   └── vector_store/
│       └── chroma_adapter.py   # ChromaDB 适配器
└── api/                         # HTTP 接口
    └── routes.py               # FastAPI 路由
```

### 关键组件

#### 领域层

**聚合根**：
- `KnowledgeBase`：知识库聚合根
  - 关键方法：`add_document()`, `search()`, `delete_document()`
  - 不变式：知识库必须有唯一的 ID，文档不能重复

**实体**：
- `Document`：文档实体
  - 属性：title, content, metadata, chunks

**值对象**：
- `DocumentChunk`：文档分块
  - 属性：content, embedding, metadata

#### 应用层

**应用服务**：
- `KnowledgeBaseService` (kb_service)：知识库服务
  - 关键用例：
    - `create_kb(name, description)`: 创建知识库
    - `upload_document(kb_id, file)`: 上传文档
    - `search(kb_id, query, strategy)`: 检索文档
    - `delete_document(kb_id, doc_id)`: 删除文档

#### 基础设施层

**仓储**：
- `KnowledgeBaseRepositoryImpl`：知识库仓储实现
  - 存储：PostgreSQL（元数据）+ ChromaDB（向量）

**适配器**：
- `ChromaAdapter`：ChromaDB 适配器
  - 职责：封装 ChromaDB 调用

## 公开 API

```python
# TODO: 待完善公开 API

from src.knowledge.application import kb_service
from src.knowledge.domain import KnowledgeBase, Document, RetrievalStrategy
```

## 依赖关系

### 内部依赖
- `_infrastructure.embedding`：向量化服务
- `_infrastructure.database`：数据库持久化
- `_shared.domain`：共享领域类型

### 外部依赖
- `chromadb`：向量数据库
- `langchain`：文档分块和加载

## 使用示例

```python
from src.knowledge.application import kb_service

# 创建知识库
kb = await kb_service.create_kb(
    name="技术文档",
    description="公司技术文档库",
)

# 上传文档
doc = await kb_service.upload_document(
    kb_id=kb.id,
    file=file_content,
    metadata={"source": "wiki"},
)

# 检索文档
results = await kb_service.search(
    kb_id=kb.id,
    query="如何部署服务？",
    top_k=5,
)
```

## 配置

环境变量：
- `CHROMA_HOST`：ChromaDB 主机地址
- `CHROMA_PORT`：ChromaDB 端口
- `CHUNK_SIZE`：文档分块大小，默认 512
- `CHUNK_OVERLAP`：分块重叠大小，默认 50

## 相关文档

- [MODULE_INDEX.md](../../docs/MODULE_INDEX.md)
- [DDD_PRACTICE_GUIDE.md](../../DDD_PRACTICE_GUIDE.md)

## 待完善

- [ ] 完善公开 API 导出
- [ ] 支持更多文档格式（PDF, Word, etc.）
- [ ] 添加文档更新和版本管理
- [ ] 支持混合检索策略
- [ ] 添加检索结果的重排序（reranking）
