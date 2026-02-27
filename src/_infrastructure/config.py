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


class Settings(BaseSettings):
    # 服务配置
    app_env: str = "development"
    debug: bool = False
    port: int = 8088

    # LLM 配置
    llm_provider: str = "openai"
    llm_model: str = "qwen3-max"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama2"
    qwen_api_key: str = ""
    qwen_model: str = "qwen3.5-plus"

    # 视觉模型配置
    vision_model: str = "qwen3-vl-plus"  # 默认使用通义千问视觉模型
    vision_api_key: str = ""  # 为空时使用 qwen_api_key

    # 图像生成模型配置
    imagegen_model: str = "wan2.6-t2i"  # 默认使用通义万相
    imagegen_api_key: str = ""  # 为空时使用 qwen_api_key

    # 向量数据库
    vector_store_type: str = "chromadb"
    chroma_host: str = "localhost"
    chroma_port: int = 8000

    # 向量化参数
    search_top_k: int = 5
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_model_dir: str | None = None
    chunk_size: int = 1000
    chunk_overlap: int = 200

    # Agent 参数
    max_iterations: int = 20
    temperature: float = 0.7

    # 记忆配置
    memory: MemorySettings = Field(default_factory=MemorySettings)

    # 数据库配置
    database_url: str = ""

    # Redis 配置
    redis_url: str = "redis://localhost:6379/0"
    redis_max_connections: int = 10

    # 日志配置
    log_dir: str = "./logs"
    log_level: str = ""  # 为空时根据 app_env 自动设置：development=INFO, production=WARNING

    # 对象存储配置
    storage_type: str = "oss"  # minio 或 oss

    # MinIO 配置
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "digital-mind"
    minio_secure: bool = False

    # 阿里云 OSS 配置
    oss_access_key_id: str = ""
    oss_access_key_secret: str = ""
    oss_bucket: str = ""
    oss_endpoint: str = ""
    oss_region: str = ""

    # LangSmith 追踪配置
    langsmith_tracing: bool = Field(default=False, validation_alias="langchain_tracing_v2")
    langsmith_api_key: str | None = Field(default=None, validation_alias="langchain_api_key")
    langsmith_project: str = Field(default="digital-mind", validation_alias="langchain_project")
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    # ========== 沙箱配置 ==========
    # 沙箱执行器类型
    sandbox_executor_type: str = "opensandbox"  # docker | opensandbox | mock

    # OpenSandbox 配置
    opensandbox_domain: str = "localhost:8080"
    opensandbox_api_key: str | None = None
    opensandbox_image: str = "opensandbox/agent-sandbox:latest"
    opensandbox_timeout: int = 300

    # 沙箱资源限制
    sandbox_max_containers: int = 50
    sandbox_max_concurrent_executions: int = 20
    sandbox_pool_min_size: int = 0  # 默认为0，按需创建
    sandbox_pool_max_size: int = 10

    # 搜索工具 API Keys
    serpapi_key: str = ""
    exa_api_key: str = ""
    you_api_key: str = ""
    tavily_api_key: str = ""

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore"
    }


def get_settings() -> Settings:
    return Settings()
