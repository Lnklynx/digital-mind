"""Agent 配置模型"""
from typing import Any
from pydantic import BaseModel, Field


class AgentLLMConfig(BaseModel):
    """Agent LLM 配置"""
    provider: str = Field(..., description="LLM 供应商: openai/ollama/qwen")
    model: str = Field(..., description="模型名称")
    temperature: float = Field(default=0.7, ge=0, le=2)


class AgentUIConfig(BaseModel):
    """Agent UI 展示配置"""
    icon: str | None = None
    color: str | None = None
    avatar: str | None = None


class AgentConfig(BaseModel):
    """Agent 完整配置（运行时使用）"""
    agent_id: str = Field(..., description="唯一标识")
    name: str = Field(..., description="显示名称")
    description: str = ""
    agent_type: str = Field(default="default", description="Agent 类型，决定使用哪个实现类")

    llm_config: AgentLLMConfig
    ui_config: AgentUIConfig | None = None

    builtin_tools: list[str] = Field(default_factory=list, description="启用的内置工具ID列表，空列表表示全部内置工具")
    max_iterations: int = Field(default=10, ge=1, le=50)
    system_prompt: str = ""
    enabled: bool = True

    @classmethod
    def from_db_model(cls, model: Any) -> "AgentConfig":
        """从数据库模型构建配置"""
        return cls(
            agent_id=model.agent_id,
            name=model.name,
            description=model.description or "",
            agent_type=model.agent_type,
            llm_config=AgentLLMConfig(**model.llm_config),
            ui_config=AgentUIConfig(**model.ui_config) if model.ui_config else None,
            builtin_tools=model.builtin_tools or [],
            max_iterations=model.max_iterations,
            system_prompt=model.system_prompt or "",
            enabled=model.enabled,
        )
