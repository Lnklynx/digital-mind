"""系统工具适配器"""
import importlib
from typing import Any

from src._infrastructure.embedding.infrastructure.persistence.vector_store import vector_store
from src._shared.utils.logger import get_logger
from src.agent_core.tools.base import AbstractToolAdapter, ToolExecutionRequest, ToolExecutionResponse
from src.agent_core.tools.infrastructure.models import AgentTool
from src.knowledge.infrastructure.engine.retriever import kb_retrieval_service

logger = get_logger(__name__)


class SystemToolAdapter(AbstractToolAdapter):
    """系统工具适配器：加载并执行项目内部定义的 Python 类工具"""

    def _get_dependencies(self) -> dict:
        """懒加载获取依赖"""
        return {
            "vector_store": vector_store,
            "knowledge_retrieval_service": kb_retrieval_service,
        }

    def _get_tool_class(self, class_path: str) -> Any:
        """动态导入工具类"""
        try:
            module_path, class_name = class_path.rsplit(".", 1)
            module = importlib.import_module(module_path)
            return getattr(module, class_name)
        except (ValueError, AttributeError, ImportError) as e:
            logger.error(f"动态加载工具类失败: {class_path}", exc_info=True)
            raise ImportError(f"无法加载工具类: {class_path}") from e

    async def execute(
            self,
            tool_config: AgentTool,
            request: ToolExecutionRequest,
    ) -> ToolExecutionResponse:
        class_path = tool_config.config.get("class_path")
        if not class_path:
            return ToolExecutionResponse(
                status="error",
                content="",
                error_message=f"系统工具 '{tool_config.name}' 的配置缺少 'class_path'。",
            )

        try:
            tool_class = self._get_tool_class(class_path)
            dependencies = self._get_dependencies()

            # 准备初始化参数
            init_params = tool_config.config.get("init_params", {})

            # 从依赖项中解析构造函数参数
            constructor_args = {}
            for key, value in init_params.items():
                if value in dependencies:
                    constructor_args[key] = dependencies[value]
                else:
                    constructor_args[key] = value

            tool_instance = tool_class(**constructor_args)

            # 执行工具
            import inspect
            if not hasattr(tool_instance, "execute"):
                raise AttributeError(f"工具类 {class_path} 缺少 execute 方法")

            if inspect.iscoroutinefunction(tool_instance.execute):
                output = await tool_instance.execute(**request.arguments)
            else:
                output = tool_instance.execute(**request.arguments)

            content = str(output)
            return ToolExecutionResponse(status="success", content=content)

        except (ImportError, AttributeError, TypeError) as e:
            logger.error(f"执行系统工具 '{tool_config.name}' 失败: {e}", exc_info=True)
            return ToolExecutionResponse(
                status="error", content="", error_message=str(e)
            )
        except Exception as e:
            logger.error(f"执行系统工具 '{tool_config.name}' 时发生意外错误: {e}", exc_info=True)
            return ToolExecutionResponse(
                status="error", content="", error_message=f"执行工具时发生意外错误: {e}"
            )
