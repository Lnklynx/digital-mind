"""Agent配置验证器

负责验证Agent配置的合法性和一致性
"""
from src.agent_core.agent.config.schema import AgentConfig
from src._shared.kernel.exceptions import ValidationError


class AgentConfigValidator:
    """Agent配置验证器"""

    @staticmethod
    def validate(config: AgentConfig) -> None:
        """验证配置

        Args:
            config: Agent配置

        Raises:
            ValidationError: 配置验证失败
        """
        # 验证LLM配置
        AgentConfigValidator._validate_llm_config(config)

        # 验证上下文配置
        AgentConfigValidator._validate_context_config(config)

        # 验证记忆配置
        AgentConfigValidator._validate_memory_config(config)

        # 验证工具配置
        AgentConfigValidator._validate_tool_config(config)

    @staticmethod
    def _validate_llm_config(config: AgentConfig) -> None:
        """验证LLM配置"""
        llm = config.llm_config

        # 验证provider
        valid_providers = ["openai", "ollama", "qwen", "anthropic"]
        if llm.provider not in valid_providers:
            raise ValidationError(
                f"不支持的LLM provider: {llm.provider}，"
                f"支持的provider: {', '.join(valid_providers)}"
            )

        # 验证model不为空
        if not llm.model or not llm.model.strip():
            raise ValidationError("LLM model不能为空")

    @staticmethod
    def _validate_context_config(config: AgentConfig) -> None:
        """验证上下文配置"""
        ctx = config.context

        # 验证split_threshold合理性
        if ctx.split_threshold < 100:
            raise ValidationError("split_threshold不能小于100")

        # 验证max_hot_tokens合理性
        if ctx.max_hot_tokens < 10000:
            raise ValidationError("max_hot_tokens不能小于10000")

    @staticmethod
    def _validate_memory_config(config: AgentConfig) -> None:
        """验证记忆配置"""
        mem = config.memory

        # 验证retriever_weights
        if mem.retriever_weights:
            for key, weight in mem.retriever_weights.items():
                if weight < 0 or weight > 1:
                    raise ValidationError(
                        f"retriever_weights中的权重必须在0-1之间: {key}={weight}"
                    )

        # 验证top_k
        if mem.top_k < 1:
            raise ValidationError("top_k不能小于1")

    @staticmethod
    def _validate_tool_config(config: AgentConfig) -> None:
        """验证工具配置"""
        # 验证builtin_tools不包含重复项
        if len(config.builtin_tools) != len(set(config.builtin_tools)):
            raise ValidationError("builtin_tools包含重复项")
