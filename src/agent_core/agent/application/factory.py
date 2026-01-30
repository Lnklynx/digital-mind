"""Agent工厂 - 从配置构建Agent实例

负责从配置构建完整的Agent实例，包括所有依赖组件。
"""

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
from src.agent_core.memory.application.memory_service import MemoryApplicationService
from src.agent_core.tools.core.registry import ToolRegistry
from src.conversation.application.conversation_service import convo_service

logger = get_logger(__name__)


class AgentFactory:
    """Agent工厂 - 负责从配置构建完整的Agent实例

    职责：
    1. 加载Agent配置
    2. 构建Agent专属的依赖组件（上下文、记忆、工具）
    3. 组装完整的Agent实例

    特点：
    - 接收基础设施依赖（VectorStore, ConversationService, ConfigRepository）
    - 为每个Agent创建独立的组件实例
    - 配置驱动的构建过程
    """

    def __init__(self):
        """初始化Agent工厂

        """
        self._config_repository = AgentConfigRepositoryImpl()

        logger.info("AgentFactory初始化完成")

    @property
    def _vector_store(self):
        from src._infrastructure.embedding.infrastructure.persistence.vector_store import get_vector_store
        return get_vector_store()

    @property
    def _sandbox_manager(self):
        """获取沙箱管理器实例

        Returns:
            SandboxSessionManager 或 None
        """
        try:
            # 尝试从 FastAPI app.state 获取
            from app import app
            if hasattr(app, 'state') and hasattr(app.state, 'sandbox_manager'):
                return app.state.sandbox_manager
        except Exception:
            pass

        return None

    async def create(
            self,
            agent_id: str,
            user_id: str | None = None,
            conversation_id: str | None = None,
    ) -> Agent:
        """从配置创建Agent实例

        Args:
            agent_id: Agent ID
            user_id: 用户ID（用于记忆服务）
            conversation_id: 会话UID

        Returns:
            完整的Agent实例
        """
        logger.info(f"开始创建Agent | agent_id: {agent_id}, user_id: {user_id}, conversation_id: {conversation_id}")

        # 1. 加载配置
        config = await self._load_config(agent_id)

        # 2. 构建上下文服务（Agent专属）
        context_service = self._build_context_manager(config)

        # 3. 构建记忆服务（Agent专属，可选）
        memory_service = await self._build_memory_service(config, user_id)

        # 4. 构建工具注册表（Agent专属）
        tool_registry = await self._build_tool_registry(config, context_service, user_id, conversation_id)

        # 5. 构建Prompt构建器
        prompt_builder = self._build_prompt_builder(config, memory_service)

        # 6. 组装Agent
        agent = Agent(
            config=config,
            context_service=context_service,
            memory_service=memory_service,
            tool_registry=tool_registry,
            prompt_builder=prompt_builder,
            conversation_service=convo_service,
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
        # 1. 尝试通过agent_id加载配置
        config = await self._config_repository.find_by_id(agent_id)
        if config:
            logger.info(f"配置加载成功 | agent_id: {agent_id}")
            return config

        # 2. 尝试加载默认配置
        logger.warning(f"Agent配置不存在，尝试使用默认配置 | agent_id: {agent_id}")
        default_config = await self._config_repository.find_default()
        if default_config:
            logger.info("使用默认Agent配置")
            return default_config

        # 3. 如果都没有，创建硬编码的默认配置
        logger.warning("默认Agent配置也不存在，使用硬编码默认配置")
        return AgentConfig.create_default(
            agent_id="default",
            name="Default Agent",
        )

    def _build_context_manager(self, config: AgentConfig) -> ContextService:
        """构建上下文服务（Agent专属）

        Args:
            config: Agent配置

        Returns:
            ContextService实例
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
        compression_strategy = HistoryCompressionStrategy(
            threshold=0.8  # 当使用率超过80%时触发压缩
        )

        # 创建WarmStore（使用Redis）
        from src.agent_core.context.infrastructure.store.redis import RedisWarmStore
        from src._infrastructure.config import get_settings
        settings = get_settings()
        warm_store = RedisWarmStore(
            redis_url=settings.redis_url,
            max_connections=settings.redis_max_connections,
        )

        # 创建工具结果摘要策略（使用配置中的模型）
        llm_adapter = LLMAdapter(model=agent_context_config.model)
        tool_summarization_strategy = ToolResultSummarizationStrategy(
            llm_port=llm_adapter
        )

        # 创建Agent专属的ContextService
        context_service = ContextService(
            config=context_config,
            compression_strategy=compression_strategy,
            warm_store=warm_store,
            tool_summarization_strategy=tool_summarization_strategy,
        )

        logger.info(
            f"ContextService创建完成 | "
            f"max_hot: {context_config.max_hot_tokens}"
        )

        return context_service

    async def _build_memory_service(
            self,
            config: AgentConfig,
            user_id: str | None,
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
            # 创建Agent专属的MemoryApplicationService（使用配置中的模型）
            memory_service = MemoryApplicationService(
                embedding_store=self._vector_store,
                llm_model=config.memory.model,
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
            context_service: ContextService,
            user_id: str | None = None,
            conversation_id: str | None = None,
    ) -> ToolRegistry:
        """构建工具注册表（Agent专属）

        Args:
            config: Agent配置
            context_service: 上下文服务
            user_id: 用户ID（用于加载用户自定义工具）
            conversation_id: 会话UID

        Returns:
            ToolRegistry实例
        """
        from src.agent_core.tools.builtin import TOOL_NAME_MAP, get_builtin_tool

        # 创建Agent专属的ToolRegistry
        tool_registry = ToolRegistry()

        # 确定要加载的内置工具列表
        # 如果配置为空列表，则加载所有内置工具
        builtin_tool_names = (
            config.builtin_tools if config.builtin_tools
            else list(TOOL_NAME_MAP.keys())
        )

        # 获取沙箱管理器
        # 注册内置工具
        for tool_name in builtin_tool_names:
            try:
                tool = get_builtin_tool(
                    tool_name,
                    context_service,
                    None,
                    conversation_id,
                )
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
            user_id: str,
    ) -> None:
        """注册用户自定义工具

        Args:
            tool_registry: 工具注册表
            user_id: 用户ID
        """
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
