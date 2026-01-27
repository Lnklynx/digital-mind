"""Agent配置模型

新的配置系统采用分组管理，包括：
- 基础信息
- LLM配置
- 上下文配置
- 记忆配置
- 功能配置
- 工具配置
- 执行配置
"""
from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class AgentLLMConfig(BaseModel):
    """Agent LLM配置"""
    provider: str = Field(..., description="LLM供应商: openai/ollama/qwen")
    model: str = Field(..., description="模型名称")
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int | None = Field(default=None, description="最大生成token数")
    base_url: str | None = Field(default=None, description="自定义API地址")


class AgentContextConfig(BaseModel):
    """上下文配置"""
    model: str = Field(
        default="qwen-turbo",
        description="上下文处理模型（用于工具结果压缩等）"
    )
    split_threshold: int = Field(
        default=1000,
        description="工具结果分流阈值（字符数）",
        ge=100,
        le=10000
    )
    max_hot_tokens: int = Field(
        default=100000,
        description="Hot上下文最大token数",
        ge=10000,
        le=1000000
    )
    session_ttl_seconds: int = Field(
        default=3600,
        description="会话TTL（秒）",
        ge=60,
        le=86400
    )
    enable_compression: bool = Field(
        default=True,
        description="是否启用上下文压缩"
    )


class AgentMemoryConfig(BaseModel):
    """记忆配置"""
    model: str = Field(
        default="qwen-turbo",
        description="记忆处理模型（用于记忆提取、反思等）"
    )
    retriever_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "vector": 1.0,
            "keyword": 0.8,
            "entity": 0.6
        },
        description="检索器权重配置"
    )
    top_k: int = Field(
        default=5,
        description="检索记忆数量",
        ge=1,
        le=20
    )
    confidence_threshold: float = Field(
        default=0.5,
        description="记忆置信度阈值",
        ge=0.0,
        le=1.0
    )


class AgentFeatureConfig(BaseModel):
    """功能开关配置"""
    enable_memory: bool = Field(
        default=True,
        description="是否启用记忆功能"
    )
    enable_context_compression: bool = Field(
        default=True,
        description="是否启用上下文压缩"
    )
    enable_tool_result_split: bool = Field(
        default=True,
        description="是否启用工具结果分流"
    )
    enable_resource_injection: bool = Field(
        default=True,
        description="是否启用资源注入"
    )


class AgentUIConfig(BaseModel):
    """Agent UI展示配置"""
    icon: str | None = None
    color: str | None = None
    avatar: str | None = None


class AgentConfig(BaseModel):
    """Agent完整配置（分组管理）

    这是重构后的配置模型，采用分组管理方式，
    使配置更清晰、易于维护和扩展。
    """
    # 基础信息
    agent_id: str = Field(..., description="唯一标识")
    name: str = Field(..., description="显示名称")
    description: str = Field(default="", description="描述")
    agent_type: str = Field(
        default="default",
        description="Agent类型，决定使用哪个实现类"
    )

    # LLM配置
    llm_config: AgentLLMConfig

    # 上下文配置
    context: AgentContextConfig = Field(
        default_factory=AgentContextConfig,
        description="上下文管理配置"
    )

    # 记忆配置
    memory: AgentMemoryConfig = Field(
        default_factory=AgentMemoryConfig,
        description="记忆系统配置"
    )

    # 功能配置
    features: AgentFeatureConfig = Field(
        default_factory=AgentFeatureConfig,
        description="功能开关配置"
    )

    # 工具配置
    builtin_tools: list[str] = Field(
        default_factory=list,
        description="启用的内置工具ID列表，空列表表示全部内置工具"
    )

    # 执行配置
    max_iterations: int = Field(
        default=10,
        ge=1,
        le=50,
        description="最大迭代次数"
    )
    system_prompt: str = Field(
        default="",
        description="系统提示词"
    )

    # UI配置
    ui_config: AgentUIConfig | None = Field(
        default=None,
        description="UI展示配置"
    )

    # 元数据
    enabled: bool = Field(default=True, description="是否启用")
    version: int = Field(default=1, description="配置版本")
    created_at: datetime | None = Field(default=None, description="创建时间")
    updated_at: datetime | None = Field(default=None, description="更新时间")

    @classmethod
    def from_db_model(cls, model: Any) -> "AgentConfig":
        """从数据库模型构建配置

        兼容旧的数据库模型，如果数据库中没有新的配置字段，
        则使用默认值。
        """
        # 基础字段
        config_data = {
            "agent_id": model.agent_id,
            "name": model.name,
            "description": model.description or "",
            "agent_type": model.agent_type,
            "llm_config": AgentLLMConfig(**model.llm_config),
            "builtin_tools": model.builtin_tools or [],
            "max_iterations": model.max_iterations,
            "system_prompt": model.system_prompt or "",
            "enabled": model.enabled,
        }

        # UI配置
        if model.ui_config:
            config_data["ui_config"] = AgentUIConfig(**model.ui_config)

        # 从 config_data 字段读取扩展配置
        if hasattr(model, "config_data") and model.config_data:
            extended_config = model.config_data

            # 上下文配置
            if "context" in extended_config:
                config_data["context"] = AgentContextConfig(**extended_config["context"])

            # 记忆配置
            if "memory" in extended_config:
                config_data["memory"] = AgentMemoryConfig(**extended_config["memory"])

            # 功能配置
            if "features" in extended_config:
                config_data["features"] = AgentFeatureConfig(**extended_config["features"])

        # 元数据
        if hasattr(model, "version"):
            config_data["version"] = model.version
        if hasattr(model, "created_at"):
            config_data["created_at"] = model.created_at
        if hasattr(model, "updated_at"):
            config_data["updated_at"] = model.updated_at

        return cls(**config_data)

    def to_dict(self) -> dict[str, Any]:
        """转换为字典（用于存储到数据库）"""
        return self.model_dump(exclude_none=True)

    @classmethod
    def create_default(
            cls,
            agent_id: str,
            name: str,
            llm_provider: str = "qwen",
            llm_model: str = "qwen-max",
    ) -> "AgentConfig":
        """创建默认配置"""
        return cls(
            agent_id=agent_id,
            name=name,
            llm_config=AgentLLMConfig(
                provider=llm_provider,
                model=llm_model,
            ),
        )
