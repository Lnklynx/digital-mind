"""配置管理

使用嵌套配置结构，通过顶层 BaseSettings 的 env_file 配置统一加载环境变量。
子配置类使用 BaseModel，通过环境变量覆盖默认值。
"""
import os
from functools import lru_cache
from typing import Any

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 加载 .env 文件
load_dotenv(".env")


class MemorySettings(BaseModel):
    """记忆模块配置"""
    model: str = "qwen3.5-plus"
    retriever_weights: dict[str, float] = Field(
        default_factory=lambda: {"vector": 1.0, "keyword": 0.8, "entity": 0.6}
    )
    top_k: int = 5
    confidence_threshold: float = 0.5
    enable_reflection: bool = True


class AppSettings(BaseModel):
    """应用基础配置"""
    app_env: str = "development"
    debug: bool = False
    port: int = 8088


class DatabaseSettings(BaseModel):
    """数据库配置"""
    database_url: str = ""


class RedisSettings(BaseModel):
    """Redis 配置"""
    redis_url: str = "redis://localhost:6379/0"
    redis_max_connections: int = 10


class LogSettings(BaseModel):
    """日志配置"""
    log_dir: str = "./logs"
    log_level: str = ""


class LLMProviderSettings(BaseModel):
    """LLM 提供商基础配置"""
    llm_provider: str = "openai"
    llm_model: str = "qwen3-max"
    temperature: float = 0.7
    max_iterations: int = 20


class OpenAISettings(BaseModel):
    """OpenAI 配置"""
    openai_api_key: str = ""


class AnthropicSettings(BaseModel):
    """Anthropic 配置"""
    anthropic_api_key: str = ""


class OllamaSettings(BaseModel):
    """Ollama 配置"""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama2"


class QwenSettings(BaseModel):
    """阿里云通义千问配置"""
    qwen_api_key: str = ""
    qwen_model: str = "qwen3.5-plus"


class VisionSettings(BaseModel):
    """视觉模型配置"""
    vision_model: str = "qwen3-vl-plus"
    vision_api_key: str = ""


class ImageGenSettings(BaseModel):
    """图像生成模型配置"""
    imagegen_model: str = "wan2.6-t2i"
    imagegen_api_key: str = ""


class VectorStoreSettings(BaseModel):
    """向量数据库配置"""
    vector_store_type: str = "chromadb"
    chroma_host: str = "localhost"
    chroma_port: int = 8000


class EmbeddingSettings(BaseModel):
    """向量化配置"""
    search_top_k: int = 5
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_model_dir: str | None = None
    chunk_size: int = 1000
    chunk_overlap: int = 200


class MinIOSettings(BaseModel):
    """MinIO 配置"""
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "digital-mind"
    minio_secure: bool = False


class OSSSettings(BaseModel):
    """阿里云 OSS 配置"""
    oss_access_key_id: str = ""
    oss_access_key_secret: str = ""
    oss_bucket: str = ""
    oss_endpoint: str = ""
    oss_region: str = ""


class StorageSettings(BaseModel):
    """存储配置"""
    storage_type: str = "oss"
    minio: MinIOSettings = Field(default_factory=MinIOSettings)
    oss: OSSSettings = Field(default_factory=OSSSettings)


class LangSmithSettings(BaseModel):
    """LangSmith 追踪配置"""
    langsmith_tracing: bool = False
    langsmith_api_key: str | None = None
    langsmith_project: str = "digital-mind"
    langsmith_endpoint: str = "https://api.smith.langchain.com"


class OpenSandboxSettings(BaseModel):
    """OpenSandbox 配置"""
    opensandbox_domain: str = "localhost:8080"
    opensandbox_api_key: str | None = None
    opensandbox_image: str = "opensandbox/agent-sandbox:latest"
    opensandbox_timeout: int = 300


class SandboxSettings(BaseModel):
    """沙箱配置"""
    sandbox_executor_type: str = "opensandbox"
    opensandbox: OpenSandboxSettings = Field(default_factory=OpenSandboxSettings)
    sandbox_max_containers: int = 50
    sandbox_max_concurrent_executions: int = 20
    sandbox_pool_min_size: int = 0
    sandbox_pool_max_size: int = 10


class SearchToolSettings(BaseModel):
    """搜索工具 API 配置"""
    serpapi_key: str = ""
    exa_api_key: str = ""
    you_api_key: str = ""
    tavily_api_key: str = ""


def _load_env_overrides() -> dict:
    """从环境变量加载配置覆盖"""
    return {
        # App
        "app": {
            "app_env": os.getenv("APP_ENV", "development"),
            "debug": os.getenv("DEBUG", "").lower() in ("true", "1", "yes") if os.getenv("DEBUG") else False,
            "port": int(os.getenv("PORT", 8088)),
        },
        # Database
        "database": {
            "database_url": os.getenv("DATABASE_URL", ""),
        },
        # Redis
        "redis": {
            "redis_url": os.getenv("REDIS_URL", "redis://localhost:6379/0"),
            "redis_max_connections": int(os.getenv("REDIS_MAX_CONNECTIONS", 10)),
        },
        # Log
        "log": {
            "log_dir": os.getenv("LOG_DIR", "./logs"),
            "log_level": os.getenv("LOG_LEVEL", ""),
        },
        # LLM
        "llm": {
            "llm_provider": os.getenv("LLM_PROVIDER", "openai"),
            "llm_model": os.getenv("LLM_MODEL", "qwen3-max"),
            "temperature": float(os.getenv("TEMPERATURE", 0.7)),
            "max_iterations": int(os.getenv("MAX_ITERATIONS", 20)),
        },
        # Providers
        "openai": {
            "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        },
        "anthropic": {
            "anthropic_api_key": os.getenv("ANTHROPIC_API_KEY", ""),
        },
        "ollama": {
            "ollama_base_url": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
            "ollama_model": os.getenv("OLLAMA_MODEL", "llama2"),
        },
        "qwen": {
            "qwen_api_key": os.getenv("QWEN_API_KEY", ""),
            "qwen_model": os.getenv("QWEN_MODEL", "qwen3.5-plus"),
        },
        # Vision & ImageGen
        "vision": {
            "vision_model": os.getenv("VISION_MODEL", "qwen3-vl-plus"),
            "vision_api_key": os.getenv("VISION_API_KEY", ""),
        },
        "imagegen": {
            "imagegen_model": os.getenv("IMAGEN_MODEL", "wan2.6-t2i"),
            "imagegen_api_key": os.getenv("IMAGEN_API_KEY", ""),
        },
        # Vector Store
        "vector_store": {
            "vector_store_type": os.getenv("VECTOR_STORE_TYPE", "chromadb"),
            "chroma_host": os.getenv("CHROMA_HOST", "localhost"),
            "chroma_port": int(os.getenv("CHROMA_PORT", 8000)),
        },
        # Embedding
        "embedding": {
            "search_top_k": int(os.getenv("SEARCH_TOP_K", 5)),
            "embedding_model": os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
            "embedding_model_dir": os.getenv("EMBEDDING_MODEL_DIR") or None,
            "chunk_size": int(os.getenv("CHUNK_SIZE", 1000)),
            "chunk_overlap": int(os.getenv("CHUNK_OVERLAP", 200)),
        },
        # Storage
        "storage": {
            "storage_type": os.getenv("STORAGE_TYPE", "oss"),
            "minio": {
                "minio_endpoint": os.getenv("MINIO_ENDPOINT", "localhost:9000"),
                "minio_access_key": os.getenv("MINIO_ACCESS_KEY", ""),
                "minio_secret_key": os.getenv("MINIO_SECRET_KEY", ""),
                "minio_bucket": os.getenv("MINIO_BUCKET", "digital-mind"),
                "minio_secure": os.getenv("MINIO_SECURE", "").lower() in ("true", "1", "yes") if os.getenv("MINIO_SECURE") else False,
            },
            "oss": {
                "oss_access_key_id": os.getenv("OSS_ACCESS_KEY_ID", ""),
                "oss_access_key_secret": os.getenv("OSS_ACCESS_KEY_SECRET", ""),
                "oss_bucket": os.getenv("OSS_BUCKET", ""),
                "oss_endpoint": os.getenv("OSS_ENDPOINT", ""),
                "oss_region": os.getenv("OSS_REGION", ""),
            },
        },
        # LangSmith
        "langsmith": {
            "langsmith_tracing": os.getenv("LANGSMITH_TRACING", "").lower() in ("true", "1", "yes") if os.getenv("LANGSMITH_TRACING") else False,
            "langsmith_api_key": os.getenv("LANGSMITH_API_KEY"),
            "langsmith_project": os.getenv("LANGSMITH_PROJECT", "digital-mind"),
            "langsmith_endpoint": os.getenv("LANGSMITH_ENDPOINT", "https://api.smith.langchain.com"),
        },
        # Sandbox
        "sandbox": {
            "sandbox_executor_type": os.getenv("SANDBOX_EXECUTOR_TYPE", "opensandbox"),
            "opensandbox": {
                "opensandbox_domain": os.getenv("OPENSANDBOX_DOMAIN", "localhost:8080"),
                "opensandbox_api_key": os.getenv("OPENSANDBOX_API_KEY"),
                "opensandbox_image": os.getenv("OPENSANDBOX_IMAGE", "opensandbox/agent-sandbox:latest"),
                "opensandbox_timeout": int(os.getenv("OPENSANDBOX_TIMEOUT", 300)),
            },
            "sandbox_max_containers": int(os.getenv("SANDBOX_MAX_CONTAINERS", 50)),
            "sandbox_max_concurrent_executions": int(os.getenv("SANDBOX_MAX_CONCURRENT_EXECUTIONS", 20)),
            "sandbox_pool_min_size": int(os.getenv("SANDBOX_POOL_MIN_SIZE", 0)),
            "sandbox_pool_max_size": int(os.getenv("SANDBOX_POOL_MAX_SIZE", 10)),
        },
        # Search Tools
        "search_tools": {
            "serpapi_key": os.getenv("SERPAPI_KEY", ""),
            "exa_api_key": os.getenv("EXA_API_KEY", ""),
            "you_api_key": os.getenv("YOU_API_KEY", ""),
            "tavily_api_key": os.getenv("TAVILY_API_KEY", ""),
        },
    }


class Settings(BaseSettings):
    """统一配置入口

    使用 BaseSettings 从环境变量加载配置。
    优先使用 .env 文件中的值，然后使用环境变量，最后使用默认值。
    """

    app: AppSettings = Field(default_factory=AppSettings)
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    log: LogSettings = Field(default_factory=LogSettings)

    llm: LLMProviderSettings = Field(default_factory=LLMProviderSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    anthropic: AnthropicSettings = Field(default_factory=AnthropicSettings)
    ollama: OllamaSettings = Field(default_factory=OllamaSettings)
    qwen: QwenSettings = Field(default_factory=QwenSettings)
    vision: VisionSettings = Field(default_factory=VisionSettings)
    imagegen: ImageGenSettings = Field(default_factory=ImageGenSettings)

    vector_store: VectorStoreSettings = Field(default_factory=VectorStoreSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)

    storage: StorageSettings = Field(default_factory=StorageSettings)
    langsmith: LangSmithSettings = Field(default_factory=LangSmithSettings)
    sandbox: SandboxSettings = Field(default_factory=SandboxSettings)
    search_tools: SearchToolSettings = Field(default_factory=SearchToolSettings)

    memory: MemorySettings = Field(default_factory=MemorySettings)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    def __init__(self, **data: Any):
        """初始化时加载环境变量覆盖"""
        # 先用默认值初始化
        overrides = _load_env_overrides()
        
        # 应用覆盖
        for key, value in overrides.items():
            if isinstance(value, dict):
                if key in data and isinstance(data[key], BaseModel):
                    # 更新现有模型
                    for sub_key, sub_value in value.items():
                        if isinstance(sub_value, dict) and hasattr(data[key], sub_key):
                            # 嵌套模型
                            nested = getattr(data[key], sub_key)
                            if isinstance(nested, BaseModel):
                                for nest_key, nest_value in sub_value.items():
                                    if nest_value is not None:
                                        setattr(nested, nest_key, nest_value)
                        elif sub_value is not None:
                            setattr(data[key], sub_key, sub_value)
                else:
                    data[key] = value
            else:
                data[key] = value
        
        super().__init__(**data)


@lru_cache
def get_settings() -> Settings:
    """获取配置单例"""
    return Settings()
