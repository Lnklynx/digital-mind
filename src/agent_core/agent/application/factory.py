"""Agent 构建器 - 从配置构建 Agent 实例

提供两层 API：
- build(): 底层 API，从配置构建 Agent（纯构建逻辑）
- build_from_id(): 高层 API，从 agent_id 加载配置并构建（便捷入口）
"""
from typing import Protocol

from src._shared.kernel.context_var import user_info
from src._shared.utils.logger import get_logger
from src.agent_core.agent.application.agent import Agent
from src.agent_core.agent.config.schema import AgentConfig
from src.agent_core.agent.infrastructure.persistence.agent_config_repo import AgentConfigRepositoryImpl
from src.agent_core.agent.infrastructure.prompt_builder import PromptBuilder
from src.agent_core.context import ContextService
from src.agent_core.context.domain.compression import HistoryCompressionStrategy
from src.agent_core.context.domain.summarization import ToolResultSummarizationStrategy
from src.agent_core.context.infrastructure.llm_adapter import LLMAdapter
from src.agent_core.context.types import ContextConfig
from src.agent_core.tools.core.registry import ToolRegistry
from src.conversation.application.conversation_service import convo_service

logger = get_logger(__name__)


class AgentConfigRepository(Protocol):
    """Agent 配置仓库协议"""

    async def find_by_id(self, agent_id: str) -> AgentConfig | None: ...
    async def find_default(self) -> AgentConfig | None: ...


# ========== 公开 API ==========


async def build(config: AgentConfig) -> Agent:
    """从配置构建 Agent 实例（底层 API）

    Args:
        config: Agent 配置

    Returns:
        完整的 Agent 实例
    """
    logger.info(f"开始构建 Agent | agent_id: {config.agent_id}")

    context_service = _build_context_service(config)
    tool_registry = await _build_tool_registry(config)
    prompt_builder = _build_prompt_builder(config)

    agent = Agent(
        config=config,
        context_service=context_service,
        tool_registry=tool_registry,
        prompt_builder=prompt_builder,
        conversation_service=convo_service,
    )

    logger.info(f"Agent 构建完成 | agent_id: {config.agent_id}")
    return agent


async def build_from_id(
    agent_id: str,
    config_repository: AgentConfigRepository | None = None,
) -> Agent:
    """从 agent_id 加载配置并构建 Agent（高层 API）

    Args:
        agent_id: Agent ID
        config_repository: 配置仓库（可选，用于测试时注入 mock）

    Returns:
        完整的 Agent 实例
    """
    repo = config_repository or AgentConfigRepositoryImpl()
    config = await _load_config(repo, agent_id)
    return await build(config)


# ========== 私有构建函数 ==========


async def _load_config(
    repo: AgentConfigRepository,
    agent_id: str,
) -> AgentConfig:
    """加载 Agent 配置"""
    # 1. 尝试通过 agent_id 加载配置
    config = await repo.find_by_id(agent_id)
    if config:
        logger.info(f"配置加载成功 | agent_id: {agent_id}")
        return config

    # 2. 尝试加载默认配置
    logger.warning(f"Agent 配置不存在，尝试使用默认配置 | agent_id: {agent_id}")
    default_config = await repo.find_default()
    if default_config:
        logger.info("使用默认 Agent 配置")
        return default_config

    # 3. 如果都没有，创建硬编码的默认配置
    logger.warning("默认 Agent 配置也不存在，使用硬编码默认配置")
    return AgentConfig.create_default(
        agent_id="default",
        name="Default Agent",
    )


def _build_context_service(config: AgentConfig) -> ContextService:
    """构建上下文服务"""
    agent_context_config = config.context

    context_config = ContextConfig(
        max_hot_tokens=agent_context_config.max_hot_tokens,
        split_threshold=agent_context_config.split_threshold,
        session_ttl_seconds=agent_context_config.session_ttl_seconds,
    )

    compression_strategy = HistoryCompressionStrategy(
        threshold=0.8  # 当使用率超过 80% 时触发压缩
    )

    llm_adapter = LLMAdapter(model=agent_context_config.model)
    tool_summarization_strategy = ToolResultSummarizationStrategy(
        llm_port=llm_adapter
    )

    context_service = ContextService(
        config=context_config,
        compression_strategy=compression_strategy,
        tool_summarization_strategy=tool_summarization_strategy,
    )

    logger.info(f"ContextService 创建完成 | max_hot: {context_config.max_hot_tokens}")
    return context_service


async def _build_tool_registry(config: AgentConfig) -> ToolRegistry:
    """构建工具注册表"""
    from src.agent_core.tools.builtin import TOOL_NAME_MAP, get_builtin_tool

    tool_registry = ToolRegistry()

    # 注册内置工具
    builtin_tool_names = config.builtin_tools if config.builtin_tools else list(TOOL_NAME_MAP.keys())

    for tool_name in builtin_tool_names:
        try:
            tool = get_builtin_tool(tool_name)
            if tool:
                tool_registry.register(tool)
                logger.info(f"注册内置工具: {tool_name}")
            else:
                logger.warning(f"未找到内置工具: {tool_name}")
        except Exception as e:
            logger.error(f"注册内置工具失败: {tool_name} | error: {e}", exc_info=True)

    # 注册用户自定义工具
    user_id = user_info.get().user_id
    await _register_custom_tools(tool_registry, user_id)

    logger.info(f"ToolRegistry 创建完成 | tool_count: {len(tool_registry)}")
    return tool_registry


def _build_prompt_builder(config: AgentConfig) -> PromptBuilder:
    """构建 Prompt 构建器"""
    prompt_builder = PromptBuilder(
        system_prompt=config.system_prompt,
        enable_memory=config.features.enable_memory,
        memory_config=config.memory if config.features.enable_memory else None,
    )

    logger.info(f"PromptBuilder 创建完成 | enable_memory: {config.features.enable_memory}")
    return prompt_builder


async def _register_custom_tools(
    tool_registry: ToolRegistry,
    user_id: str,
) -> None:
    """注册用户自定义工具"""
    from src.agent_core.tools import ToolService
    from src.agent_core.tools.core.custom_tool_wrapper import CustomToolWrapper

    try:
        tool_service = ToolService()
        custom_tools = await tool_service.list_enabled_tools(user_id)

        for agent_tool in custom_tools:
            try:
                wrapper = CustomToolWrapper(agent_tool)
                tool_registry.register(wrapper)
                logger.info(f"注册自定义工具: {agent_tool.name}")
            except Exception as e:
                logger.error(
                    f"注册自定义工具失败: {agent_tool.name} | error: {e}",
                    exc_info=True
                )

        logger.info(f"自定义工具加载完成 | count: {len(custom_tools)}")

    except Exception as e:
        logger.error(f"加载自定义工具失败: {e}", exc_info=True)
