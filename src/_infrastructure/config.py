from pydantic import Field
from pydantic_settings import BaseSettings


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
    deepseek_api_key: str = ""
    kimi_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama2"
    qwen_api_key: str = ""
    qwen_model: str = "qwen-turbo"
    qwen_use_http: bool = True
    qwen_asr_model: str = "qwen3-asr-flash"  # 新一代 ASR 模型，支持多语言识别
    summary_model: str = "qwen-turbo"

    # 视觉模型配置
    vision_model: str = "qwen-vl-max"  # 默认使用通义千问视觉模型
    vision_api_key: str = ""  # 为空时使用 qwen_api_key

    # 图像生成模型配置
    imagegen_model: str = "wanx-v1"  # 默认使用通义万相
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
    opensandbox_image: str = "opensandbox/playwright"
    opensandbox_timeout: int = 300

    # Docker 沙箱配置（保留）
    docker_sandbox_image: str = "python:3.10-slim"
    docker_sandbox_memory_limit: str = "1g"
    docker_sandbox_cpu_quota: int = 50000

    # 沙箱资源限制
    sandbox_max_containers: int = 50
    sandbox_max_concurrent_executions: int = 20
    sandbox_pool_min_size: int = 0  # 默认为0，按需创建
    sandbox_pool_max_size: int = 10

    # 沙箱工作区目录
    sandbox_workspace_base_dir: str = "/tmp/sandbox_workspaces"

    # 浏览器可视化配置
    browser_visualization_enabled: bool = True  # 是否启用浏览器可视化
    browser_frame_quality: int = 80  # 截图 JPEG 质量 (1-100)

    # 搜索工具 API Keys
    serpapi_key: str = ""
    exa_api_key: str = ""
    tavily_api_key: str = ""
    you_api_key: str = ""

    # 搜索工具通用配置
    search_cache_ttl: int = 3600  # 缓存过期时间（秒）
    search_timeout: float = 10.0  # 请求超时（秒）

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore"
    }


def get_settings() -> Settings:
    return Settings()
