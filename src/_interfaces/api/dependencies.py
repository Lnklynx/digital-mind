"""FastAPI 依赖注入 - 仅基础设施和轻量服务"""
from functools import lru_cache

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from redis.asyncio import Redis

from src._infrastructure.websocket import WebSocketHandler
from src.conversation import ConversationService
from src._infrastructure.event import EventService, event_service
from src._infrastructure.database import get_async_session
from src.conversation import TaskApplicationService, TaskRepositoryImpl
from src.agent_core.tools import ToolService
from src._infrastructure.config import get_settings
from src._infrastructure.embedding.infrastructure.persistence.vector_store import VectorStore
from src._infrastructure.embedding.registry import EmbedderRegistry
from src.agent_core.memory import MemoryApplicationService
from src.agent_core.memory.infrastructure.adapters import KBEmbeddingAdapter
from src.resource.infrastructure.persistence.resource_repo import ResourceRepo
from src.resource.application.resource_service import ResourceService
from src._infrastructure.storage import MinIOStorage, OSSStorage
from src.speech.application.speech_service import SpeechService

# 默认用户 ID（系统启动时确保存在）
DEFAULT_USER_ID = 1
MEMORY_COLLECTION = "memory"


# ========== 基础设施（进程级单例） ==========

@lru_cache()
def get_vector_store() -> VectorStore:
    settings = get_settings()
    return VectorStore(host=settings.chroma_host, port=settings.chroma_port)


@lru_cache()
def get_redis() -> Redis:
    """获取Redis客户端（进程级单例）"""
    settings = get_settings()
    return Redis.from_url(settings.redis_url, decode_responses=False)


@lru_cache()
def get_memory_service() -> MemoryApplicationService:
    """获取记忆服务（进程级单例）"""
    settings = get_settings()
    vector_store = VectorStore(
        host=settings.chroma_host,
        port=settings.chroma_port,
        collection_name=MEMORY_COLLECTION
    )
    embedder = EmbedderRegistry.get(settings.embedding_model)
    adapter = KBEmbeddingAdapter(vector_store=vector_store, embedder=embedder)
    return MemoryApplicationService(embedding_store=adapter, llm_model=settings.llm_model)


def get_event_service() -> EventService:
    """获取事件服务（全局单例）"""
    return event_service


@lru_cache()
def get_minio_storage() -> MinIOStorage:
    """获取 MinIO 存储客户端"""
    settings = get_settings()
    return MinIOStorage(
        endpoint=settings.minio_endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        bucket=settings.minio_bucket,
        secure=settings.minio_secure,
    )


@lru_cache()
def get_oss_storage() -> OSSStorage | None:
    """获取 OSS 存储客户端（如果配置了的话）"""
    settings = get_settings()
    if not settings.oss_access_key_id or not settings.oss_bucket:
        return None
    return OSSStorage(
        access_key_id=settings.oss_access_key_id,
        access_key_secret=settings.oss_access_key_secret,
        bucket=settings.oss_bucket,
        endpoint=settings.oss_endpoint,
        region=settings.oss_region,
    )


@lru_cache()
def get_storage() -> MinIOStorage | OSSStorage:
    """获取当前配置的存储客户端（进程级单例）"""
    settings = get_settings()

    if settings.storage_type == "oss":
        storage = get_oss_storage()
        if storage is None:
            raise ValueError("OSS 配置不完整，请检查环境变量")
        return storage
    else:
        return get_minio_storage()


# ========== 用户 ==========

def get_current_user_id() -> int:
    """获取当前用户 ID（暂时返回默认用户）"""
    return DEFAULT_USER_ID


# ========== 轻量服务（无状态） ==========

def get_task_application_service() -> TaskApplicationService:
    """获取任务应用服务"""
    return TaskApplicationService(repository=TaskRepositoryImpl())


def get_conversation_service() -> ConversationService:
    return ConversationService()


def get_tool_service() -> ToolService:
    return ToolService()


async def get_resource_service(db: AsyncSession = Depends(get_async_session)) -> ResourceService:
    """获取资源服务"""
    # 根据配置获取存储实例
    settings = get_settings()
    minio_storage = get_minio_storage()
    oss_storage = get_oss_storage()

    return ResourceService(
        minio_storage=minio_storage,
        oss_storage=oss_storage,
        repo=ResourceRepo(db)
    )


def get_speech_service() -> SpeechService:
    """获取语音服务"""
    return SpeechService()


async def get_event_service_with_db(db: AsyncSession = Depends(get_async_session)) -> EventService:
    """获取带数据库会话的事件服务（用于查询）"""
    return event_service


async def get_kb_service(db: AsyncSession = Depends(get_async_session)):
    """获取知识库服务"""
    from src.knowledge.application.knowledge_service import KnowledgeBaseService
    from src.knowledge.infrastructure.persistence import KnowledgeBaseRepo, DocumentRepo
    from src.knowledge.infrastructure.engine.pipeline import IngestionPipeline

    vector_store = get_vector_store()
    kb_repo = KnowledgeBaseRepo(db)
    doc_repo = DocumentRepo(db)
    pipeline = IngestionPipeline(vector_store=vector_store)

    return KnowledgeBaseService(kb_repo=kb_repo, doc_repo=doc_repo, pipeline=pipeline)


# ========== V2 架构依赖 ==========

@lru_cache()
def get_agent_factory():
    """获取Agent工厂（新架构）"""
    from src.agent_core.agent.application.factory import AgentFactory

    # 获取基础设施依赖
    vector_store = get_vector_store()
    conversation_service = get_conversation_service()

    return AgentFactory(
        vector_store=vector_store,
        conversation_service=conversation_service,
    )


def get_chat_service(
        resource_service: ResourceService = Depends(get_resource_service),
):
    """获取聊天编排器（V2 架构）"""
    from src.conversation import Orchestrator

    agent_factory = get_agent_factory()

    # 注入所有需要的服务
    return Orchestrator(
        agent_factory=agent_factory,
        task_service=get_task_application_service(),
        conversation_service=get_conversation_service(),
        resource_service=resource_service,
        memory_service=get_memory_service(),
    )


def get_chat_service_for_websocket():
    """获取用于WebSocket的Orchestrator"""
    from src.conversation import Orchestrator

    agent_factory = get_agent_factory()

    return Orchestrator(
        agent_factory=agent_factory,
        task_service=get_task_application_service(),
        conversation_service=get_conversation_service(),
        resource_service=None,
        memory_service=get_memory_service(),
    )


# ========== WebSocket 依赖 ==========

@lru_cache()
def get_websocket_handler() -> "WebSocketHandler":
    """获取WebSocket处理器（进程级单例）
    
    返回：
        WebSocketHandler 实例
    """
    from src._infrastructure.websocket.application import WebSocketHandler
    from src._infrastructure.websocket.infrastructure import WebSocketManager

    ws_manager = WebSocketManager()
    chat_service = get_chat_service_for_websocket()
    handler = WebSocketHandler(ws_manager, chat_service=chat_service)

    return handler


def get_websocket_services():
    """获取WebSocket服务（已弃用，用于兼容）
    
    注：该函数已移至 get_websocket_handler()，此函数仅保留用于兼容 app.py
    """
    from src._infrastructure.websocket.infrastructure import (
        WebSocketManager,
        WebSocketSubscriber,
    )

    handler = get_websocket_handler()
    ws_manager = WebSocketManager()
    ws_subscriber = WebSocketSubscriber(ws_manager)

    return handler, handler, ws_subscriber
