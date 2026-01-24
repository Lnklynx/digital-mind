"""Agent工厂 - 从配置构建Agent实例

负责从配置构建完整的Agent实例，包括所有依赖组件。
"""
from typing import TYPE_CHECKING

from src.agent.config.loader import AgentConfigLoader
from src.agent.config.schema import AgentConfig
from src.agent.core.agent import Agent
from src.agent.core.prompt_builder import PromptBuilder
from src.context import ContextManager
from src.context.domain.compression import SummaryCompressionStrategy
from src.context.types import ContextConfig
from src.memory.application.memory_service import MemoryApplicationService
from src.tools.core.registry import ToolRegistry
from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.conversation import ConversationService
    from src.memory.domain.ports import EmbeddingStore

logger = get_logger(__name__)


class AgentFactory:
    """Agent工厂 - 负责从配置构建完整的Agent实例

    职责：
    1. 加载Agent配置
    2. 构建Agent专属的依赖组件（上下文、记忆、工具）
    3. 组装完整的Agent实例

    特点：
    - 接收基础设施依赖（VectorStore, ConversationService）
    - 为每个Agent创建独立的组件实例
    - 配置驱动的构建过程
    """

    def __init__(
            self,
            vector_store: "EmbeddingStore" = None,
            conversation_service: "ConversationService" = None,
    ):
        """初始化Agent工厂

        Args:
            vector_store: 向量存储（用于记忆服务）
            conversation_service: 会话服务（用于消息持久化）
        """
        self._vector_store = vector_store
        self._conversation_service = conversation_service

        logger.info("AgentFactory初始化完成")

    async def create(
            self,
            agent_id: str,
            user_id: int | None = None,
            conversation_uid: str | None = None,
    ) -> Agent:
        """从配置创建Agent实例

        Args:
            agent_id: Agent ID
            user_id: 用户ID（用于记忆服务）
            conversation_uid: 会话UID（用于 Cowork 功能）

        Returns:
            完整的Agent实例
        """
        logger.info(f"开始创建Agent | agent_id: {agent_id}, user_id: {user_id}, conversation_uid: {conversation_uid}")

        # 1. 加载配置
        config = await self._load_config(agent_id)

        # 2. 构建上下文管理器（Agent专属）
        context_manager = self._build_context_manager(config)

        # 3. 构建记忆服务（Agent专属，可选）
        memory_service = await self._build_memory_service(config, user_id)

        # 4. 构建工具注册表（Agent专属）
        tool_registry = await self._build_tool_registry(config, context_manager, user_id, conversation_uid)

        # 5. 构建Prompt构建器
        prompt_builder = self._build_prompt_builder(config, memory_service)

        # 6. 获取会话服务（使用注入的或创建新的）
        conversation_service = self._conversation_service
        if conversation_service is None:
            from src.conversation import ConversationService
            conversation_service = ConversationService()

        # 7. 组装Agent
        agent = Agent(
            config=config,
            context_service=context_manager,
            memory_service=memory_service,
            tool_registry=tool_registry,
            prompt_builder=prompt_builder,
            conversation_service=conversation_service,
        )

        logger.info(f"Agent创建完成 | agent_id: {agent_id}")

        return agent

    async def _load_config(self, agent_id: str) -> AgentConfig:
        """加载Agent配置

        Args:
            agent_id: Agent ID

        Returns:
            AgentConfig实例
        """
        try:
            config = await AgentConfigLoader.load_by_id(agent_id)
            logger.info(f"配置加载成功 | agent_id: {agent_id}")
            return config
        except Exception as e:
            logger.warning(
                f"加载Agent配置失败，使用默认配置 | agent_id: {agent_id}, error: {e}"
            )
            # 如果加载失败，尝试使用默认配置
            return await AgentConfigLoader.load_default()

    def _build_context_manager(self, config: AgentConfig) -> ContextManager:
        """构建上下文服务（Agent专属）

        Args:
            config: Agent配置

        Returns:
            ContextManager实例
        """
        # 使用配置中的上下文设置
        agent_context_config = config.context

        # 创建ContextConfig
        context_config = ContextConfig(
            max_hot_tokens=agent_context_config.max_hot_tokens,
            split_threshold=agent_context_config.split_threshold,
            session_ttl_seconds=agent_context_config.session_ttl_seconds,
        )

        # 创建压缩策略
        compression_strategy = SummaryCompressionStrategy(
            threshold=0.8  # 当使用率超过80%时触发压缩
        )

        # 创建WarmStore（使用Redis）
        from src.context.infrastructure.store.redis import RedisWarmStore
        from src._infrastructure.config import get_settings
        settings = get_settings()
        warm_store = RedisWarmStore(
            redis_url=settings.redis_url,
            max_connections=settings.redis_max_connections,
        )

        # 创建工具结果摘要器
        from src.context.infrastructure.summarizer import ToolResultSummarizer
        tool_summarizer = ToolResultSummarizer(model="qwen-turbo")

        # 创建Agent专属的ContextManager
        context_manager = ContextManager(
            config=context_config,
            compression_strategy=compression_strategy,
            warm_store=warm_store,
            tool_summarizer=tool_summarizer,
        )

        logger.info(
            f"ContextManager创建完成 | "
            f"max_hot: {context_config.max_hot_tokens}"
        )

        return context_manager

    async def _build_memory_service(
            self,
            config: AgentConfig,
            user_id: int | None,
    ) -> MemoryApplicationService | None:
        """构建记忆服务（Agent专属，可选）

        Args:
            config: Agent配置
            user_id: 用户ID

        Returns:
            MemoryApplicationService实例或None
        """
        # 检查是否启用记忆功能
        if not config.features.enable_memory:
            logger.info("记忆功能未启用")
            return None

        if not user_id:
            logger.warning("记忆功能已启用，但未提供user_id")
            return None

        if not self._vector_store:
            logger.warning("记忆功能已启用，但未提供vector_store")
            return None

        try:
            # 创建Agent专属的MemoryApplicationService
            memory_service = MemoryApplicationService(
                embedding_store=self._vector_store,
                llm_model=config.model,
                enable_reflection=True,
            )

            logger.info(
                f"MemoryApplicationService创建完成 | "
                f"user_id: {user_id}"
            )

            return memory_service

        except Exception as e:
            logger.error(f"创建MemoryApplicationService失败: {e}", exc_info=True)
            return None

    async def _build_tool_registry(
            self,
            config: AgentConfig,
            context_manager: ContextManager,
            user_id: int | None = None,
            conversation_uid: str | None = None,
    ) -> ToolRegistry:
        """构建工具注册表（Agent专属）

        Args:
            config: Agent配置
            context_manager: 上下文管理器
            user_id: 用户ID（用于加载用户自定义工具）
            conversation_uid: 会话UID（用于 Cowork 功能）

        Returns:
            ToolRegistry实例
        """
        from src.tools.builtin import TOOL_NAME_MAP, get_builtin_tool

        # 创建Agent专属的ToolRegistry
        tool_registry = ToolRegistry()

        # 生成 Cowork session_id（如果启用）
        session_id = None
        if config.features.enable_cowork and user_id and conversation_uid:
            session_id = f"cowork:{user_id}:{conversation_uid}"
            logger.info(f"Cowork 功能已启用 | session_id: {session_id}")

        # 确定要加载的内置工具列表
        # 如果配置为空列表，则加载所有内置工具
        builtin_tool_names = (
            config.builtin_tools if config.builtin_tools
            else list(TOOL_NAME_MAP.keys())
        )

        # 注册内置工具
        for tool_name in builtin_tool_names:
            try:
                tool = get_builtin_tool(tool_name, context_manager, session_id)
                if tool:
                    tool_registry.register(tool)
                    logger.info(f"注册内置工具: {tool_name}")
                else:
                    logger.warning(f"未找到内置工具: {tool_name}")
            except Exception as e:
                logger.error(
                    f"注册内置工具失败: {tool_name} | error: {e}",
                    exc_info=True
                )

        # 如果启用 Cowork，注册 Cowork 工具
        if config.features.enable_cowork and session_id:
            try:
                from src.cowork.tools.remote_bash import RemoteBashTool
                from src.cowork.tools.remote_file import RemoteFileTool

                tool_registry.register(RemoteBashTool(session_id))
                tool_registry.register(RemoteFileTool(session_id))
                logger.info("Cowork 工具注册完成")
            except Exception as e:
                logger.error(f"注册 Cowork 工具失败: {e}", exc_info=True)

        # 注册用户自定义工具
        if user_id:
            await self._register_custom_tools(tool_registry, user_id)

        logger.info(
            f"ToolRegistry创建完成 | "
            f"tool_count: {len(tool_registry)}"
        )

        return tool_registry

    def _build_prompt_builder(
            self,
            config: AgentConfig,
            memory_service: MemoryApplicationService | None,
    ) -> PromptBuilder:
        """构建Prompt构建器

        Args:
            config: Agent配置
            memory_service: 记忆服务（可选）

        Returns:
            PromptBuilder实例
        """
        prompt_builder = PromptBuilder(
            system_prompt=config.system_prompt,
            memory_service=memory_service,
            max_iterations=config.max_iterations,
        )

        logger.info("PromptBuilder创建完成")

        return prompt_builder

    async def _register_custom_tools(
            self,
            tool_registry: ToolRegistry,
            user_id: int,
    ) -> None:
        """注册用户自定义工具

        Args:
            tool_registry: 工具注册表
            user_id: 用户ID
        """
        from src.tools import ToolService
        from src.tools.core.custom_tool_wrapper import CustomToolWrapper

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
