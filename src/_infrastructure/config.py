from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class MemorySettings(BaseModel):
    """记忆模块全局配置"""

    model: str = "gpt-5.2"
    retriever_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "vector": 1.0,
            "keyword": 0.8,
            "entity": 0.6,
        }
    )
    top_k: int = 5
    confidence_threshold: float = 0.5
    enable_reflection: bool = True


class AppSettings(BaseSettings):
    """应用基础配置"""
    app_env: str = Field(default="development", validation_alias="APP_ENV")
    debug: bool = Field(default=False, validation_alias="DEBUG")
    port: int = Field(default=8088, validation_alias="PORT")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class DatabaseSettings(BaseSettings):
    """数据库配置"""
    database_url: str = Field(default="", validation_alias="DATABASE_URL")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class RedisSettings(BaseSettings):
    """Redis 配置"""
    redis_url: str = Field(default="redis://localhost:6379/0", validation_alias="REDIS_URL")
    redis_max_connections: int = Field(default=10, validation_alias="REDIS_MAX_CONNECTIONS")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class LogSettings(BaseSettings):
    """日志配置"""
    log_dir: str = Field(default="./logs", validation_alias="LOG_DIR")
    log_level: str = Field(default="", validation_alias="LOG_LEVEL")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class LLMProviderSettings(BaseSettings):
    """LLM 提供商基础配置"""
    llm_provider: str = Field(default="openai", validation_alias="LLM_PROVIDER")
    llm_model: str = Field(default="qwen3-max", validation_alias="LLM_MODEL")
    temperature: float = Field(default=0.7, validation_alias="TEMPERATURE")
    max_iterations: int = Field(default=20, validation_alias="MAX_ITERATIONS")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class OpenAISettings(BaseSettings):
    """OpenAI 配置"""
    openai_api_key: str = Field(default="", validation_alias="OPENAI_API_KEY")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class AnthropicSettings(BaseSettings):
    """Anthropic 配置"""
    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class OllamaSettings(BaseSettings):
    """Ollama 配置"""
    ollama_base_url: str = Field(default="http://localhost:11434", validation_alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama2", validation_alias="OLLAMA_MODEL")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class QwenSettings(BaseSettings):
    """阿里云通义千问配置"""
    qwen_api_key: str = Field(default="", validation_alias="QWEN_API_KEY")
    qwen_model: str = Field(default="qwen3.5-plus", validation_alias="QWEN_MODEL")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class VisionSettings(BaseSettings):
    """视觉模型配置"""
    vision_model: str = Field(default="qwen3-vl-plus", validation_alias="VISION_MODEL")
    vision_api_key: str = Field(default="", validation_alias="VISION_API_KEY")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class ImageGenSettings(BaseSettings):
    """图像生成模型配置"""
    imagegen_model: str = Field(default="wan2.6-t2i", validation_alias="IMAGEN_MODEL")
    imagegen_api_key: str = Field(default="", validation_alias="IMAGEN_API_KEY")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class VectorStoreSettings(BaseSettings):
    """向量数据库配置"""
    vector_store_type: str = Field(default="chromadb", validation_alias="VECTOR_STORE_TYPE")
    chroma_host: str = Field(default="localhost", validation_alias="CHROMA_HOST")
    chroma_port: int = Field(default=8000, validation_alias="CHROMA_PORT")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class EmbeddingSettings(BaseSettings):
    """向量化配置"""
    search_top_k: int = Field(default=5, validation_alias="SEARCH_TOP_K")
    embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2", validation_alias="EMBEDDING_MODEL")
    embedding_model_dir: str | None = Field(default=None, validation_alias="EMBEDDING_MODEL_DIR")
    chunk_size: int = Field(default=1000, validation_alias="CHUNK_SIZE")
    chunk_overlap: int = Field(default=200, validation_alias="CHUNK_OVERLAP")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class MinIOSettings(BaseSettings):
    """MinIO 配置"""
    minio_endpoint: str = Field(default="localhost:9000", validation_alias="MINIO_ENDPOINT")
    minio_access_key: str = Field(default="", validation_alias="MINIO_ACCESS_KEY")
    minio_secret_key: str = Field(default="", validation_alias="MINIO_SECRET_KEY")
    minio_bucket: str = Field(default="digital-mind", validation_alias="MINIO_BUCKET")
    minio_secure: bool = Field(default=False, validation_alias="MINIO_SECURE")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class OSSSettings(BaseSettings):
    """阿里云 OSS 配置"""
    oss_access_key_id: str = Field(default="", validation_alias="OSS_ACCESS_KEY_ID")
    oss_access_key_secret: str = Field(default="", validation_alias="OSS_ACCESS_KEY_SECRET")
    oss_bucket: str = Field(default="", validation_alias="OSS_BUCKET")
    oss_endpoint: str = Field(default="", validation_alias="OSS_ENDPOINT")
    oss_region: str = Field(default="", validation_alias="OSS_REGION")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class StorageSettings(BaseSettings):
    """存储配置"""
    storage_type: str = Field(default="oss", validation_alias="STORAGE_TYPE")
    minio: MinIOSettings = Field(default_factory=MinIOSettings)
    oss: OSSSettings = Field(default_factory=OSSSettings)

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class LangSmithSettings(BaseSettings):
    """LangSmith 追踪配置"""
    langsmith_tracing: bool = Field(default=False, validation_alias="langchain_tracing_v2")
    langsmith_api_key: str | None = Field(default=None, validation_alias="langchain_api_key")
    langsmith_project: str = Field(default="digital-mind", validation_alias="langchain_project")
    langsmith_endpoint: str = Field(default="https://api.smith.langchain.com", validation_alias="LANGSMITH_ENDPOINT")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class OpenSandboxSettings(BaseSettings):
    """OpenSandbox 配置"""
    opensandbox_domain: str = Field(default="localhost:8080", validation_alias="OPENSANDBOX_DOMAIN")
    opensandbox_api_key: str | None = Field(default=None, validation_alias="OPENSANDBOX_API_KEY")
    opensandbox_image: str = Field(default="opensandbox/agent-sandbox:latest", validation_alias="OPENSANDBOX_IMAGE")
    opensandbox_timeout: int = Field(default=300, validation_alias="OPENSANDBOX_TIMEOUT")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class SandboxSettings(BaseSettings):
    """沙箱配置"""
    sandbox_executor_type: str = Field(default="opensandbox", validation_alias="SANDBOX_EXECUTOR_TYPE")
    opensandbox: OpenSandboxSettings = Field(default_factory=OpenSandboxSettings)
    sandbox_max_containers: int = Field(default=50, validation_alias="SANDBOX_MAX_CONTAINERS")
    sandbox_max_concurrent_executions: int = Field(default=20, validation_alias="SANDBOX_MAX_CONCURRENT_EXECUTIONS")
    sandbox_pool_min_size: int = Field(default=0, validation_alias="SANDBOX_POOL_MIN_SIZE")
    sandbox_pool_max_size: int = Field(default=10, validation_alias="SANDBOX_POOL_MAX_SIZE")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class SearchToolSettings(BaseSettings):
    """搜索工具 API 配置"""
    serpapi_key: str = Field(default="", validation_alias="SERPAPI_KEY")
    exa_api_key: str = Field(default="", validation_alias="EXA_API_KEY")
    you_api_key: str = Field(default="", validation_alias="YOU_API_KEY")
    tavily_api_key: str = Field(default="", validation_alias="TAVILY_API_KEY")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


class Settings(BaseSettings):
    """统一配置入口"""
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

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
        "env_nested_delimiter": "__",
    }


def get_settings() -> Settings:
    return Settings()
