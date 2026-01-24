from pydantic import Field, BaseModel
from pydantic_settings import BaseSettings


class DockerConfig(BaseModel):
    """Docker sandbox configuration"""
    enabled: bool = True
    image: str = "cowork-sandbox:latest"
    memory_limit: str = "1g"
    cpu_quota: int = 50000  # 50% CPU
    network_mode: str = "bridge"


class ClientSandboxConfig(BaseModel):
    """Client-side sandbox configuration (for cowork tasks)"""
    level: str = "standard"  # none | basic | standard | strict
    docker: DockerConfig = Field(default_factory=DockerConfig)


class ServerWorkspaceConfig(BaseModel):
    """Server-side workspace configuration"""
    base_dir: str = "/var/lib/cowork/workspaces"
    ttl_hours: int = 24
    max_size_mb: int = 1024


class ServerResourceLimits(BaseModel):
    """Server-side resource limits"""
    max_concurrent_containers: int = 50
    total_memory_limit: str = "20g"
    total_cpu_quota: int = 1000000  # 10 cores


class ServerDockerConfig(BaseModel):
    """Server-side Docker configuration"""
    enabled: bool = True
    image: str = "cowork-sandbox:latest"
    memory_limit: str = "512m"  # More conservative for server
    cpu_quota: int = 30000  # 30% CPU
    network_mode: str = "none"  # No network by default for server


class ServerSandboxConfig(BaseModel):
    """Server-side sandbox configuration (for agent tools)"""
    level: str = "strict"  # basic | standard | strict | k8s
    enabled: bool = True  # Cannot be disabled on server
    docker: ServerDockerConfig = Field(default_factory=ServerDockerConfig)
    workspace: ServerWorkspaceConfig = Field(default_factory=ServerWorkspaceConfig)
    resource_limits: ServerResourceLimits = Field(default_factory=ServerResourceLimits)


class AuditConfig(BaseModel):
    """Audit logging configuration"""
    enabled: bool = True
    log_file: str = "~/.cowork/audit.log"
    rotate_size_mb: int = 100
    database_logging: bool = True


class SandboxConfig(BaseModel):
    """Unified sandbox configuration"""
    client_mode: ClientSandboxConfig = Field(default_factory=ClientSandboxConfig)
    server_mode: ServerSandboxConfig = Field(default_factory=ServerSandboxConfig)
    audit: AuditConfig = Field(default_factory=AuditConfig)
    rules_file: str = "./config/sandbox_rules.yaml"


class Settings(BaseSettings):
    # 服务配置
    app_env: str = "development"
    port: int = 8088
    debug: bool = False

    # LLM 配置
    llm_provider: str = "openai"
    llm_model: str = "qwen3-max"
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama2"
    qwen_api_key: str = ""
    qwen_model: str = "qwen-turbo"
    qwen_use_http: bool = True
    qwen_asr_model: str = "qwen3-asr-flash"  # 新一代 ASR 模型，支持多语言识别
    summary_model: str = "qwen-turbo"

    # 向量数据库
    vector_store_type: str = "chromadb"
    vector_db_path: str = "./data/vectordb"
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
    database_url: str = "postgresql://postgres:admin123@localhost:5432/digital_mind"

    # Redis 配置
    redis_url: str = "redis://localhost:6379/0"
    redis_max_connections: int = 10

    # 日志配置
    log_dir: str = "./logs"

    # 对象存储配置
    storage_type: str = "oss"  # minio 或 oss

    # MinIO 配置
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "digital-mind"
    minio_secure: bool = False

    # 阿里云 OSS 配置
    oss_access_key_id: str = "REDACTED_ALIBABA_ACCESS_KEY_ID"
    oss_access_key_secret: str = "REDACTED_ALIBABA_ACCESS_KEY_SECRET"
    oss_bucket: str = "aether-resource"
    oss_endpoint: str = "oss-cn-hangzhou.aliyuncs.com"  # 例如: oss-cn-hangzhou.aliyuncs.com
    oss_region: str = "cn-hangzhou"

    # LangSmith 追踪配置
    langsmith_tracing: bool = Field(default=False, validation_alias="langchain_tracing_v2")
    langsmith_api_key: str | None = Field(default=None, validation_alias="langchain_api_key")
    langsmith_project: str = Field(default="digital-mind", validation_alias="langchain_project")
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    # Sandbox 安全配置
    sandbox: SandboxConfig = Field(default_factory=SandboxConfig)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False


def get_settings() -> Settings:
    return Settings()
