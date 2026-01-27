import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src._infrastructure.event import persistence_subscriber
from src._infrastructure.websocket.api import router as websocket_router
from src._infrastructure.websocket.infrastructure.websocket_subscriber import ws_subscriber
from src.sandbox.infrastructure.lifecycle import SandboxLifecycleManager
from src.agent_core.tools.api import router as tools_router
from src.conversation.api import chat_router, conversation_router
from src.knowledge.api import document_router, knowledge_router, vector_store_router
from src.resource.api import router as resource_router
from src.speech.api import router as speech_router
from src.usage.api import router as usage_router
from src._shared.kernel.responses import error_response
from src._shared.kernel.error_codes import get_http_status
from src._shared.kernel.exceptions import BaseAppException
from src._shared.tracing import init_tracing
from src._infrastructure.config import get_settings
from src._infrastructure.database import init_db
from src._shared.utils.logger import configure_sqlalchemy_logging, get_logger, parse_log_level, setup_logger

settings = get_settings()

# 根据环境和配置确定日志级别
def _get_log_level() -> int:
    """根据配置和环境确定日志级别"""
    if settings.log_level:
        return parse_log_level(settings.log_level)
    # 未配置时根据环境自动设置
    if settings.app_env == "production":
        return logging.WARNING
    return logging.INFO  # development 环境默认 INFO

_log_level = _get_log_level()

# 初始化日志
setup_logger("digital-mind", level=_log_level, log_dir=settings.log_dir)
configure_sqlalchemy_logging(level=logging.WARNING)  # SQLAlchemy 始终 WARNING 避免过多输出
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    # 初始化追踪
    if init_tracing():
        logger.info("LangSmith 追踪已启用")

    logger.info("应用启动中...")

    # 初始化数据库
    init_db()
    logger.info("数据库初始化完成")

    # 初始化事件订阅者
    persistence_subscriber.start()
    logger.info("事件持久化订阅者已启动")

    # 注册事件总线订阅者
    ws_subscriber.start()
    logger.info("WebSocket 服务已启动")

    # 初始化沙箱服务
    sandbox_manager = None
    try:
        sandbox_manager = SandboxLifecycleManager(settings)
        sandbox_service = await sandbox_manager.startup()
        app.state.sandbox_service = sandbox_service
        logger.info("沙箱服务已启动")
    except Exception as e:
        logger.error(f"沙箱服务启动失败: {e}")
        # 根据配置决定是否继续启动
        if settings.sandbox_executor_type not in ["mock", ""]:
            logger.warning("沙箱服务启动失败，但应用将继续运行")

    yield

    # 关闭沙箱服务
    if sandbox_manager:
        await sandbox_manager.shutdown()
        logger.info("沙箱服务已关闭")

    # 停止 WebSocket 清理任务
    logger.info("WebSocket 服务已关闭")


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用实例"""
    app = FastAPI(
        title="DigitalMind 数字人平台",
        description="智能数字人平台，支持多角色定义和任务自动化",
        version="0.1.0",
        debug=settings.debug,
        lifespan=lifespan,
    )

    # 注册路由
    for router in [
        chat_router,
        conversation_router,
        knowledge_router,
        document_router,
        vector_store_router,
        resource_router,
        speech_router,
        tools_router,
        usage_router,
        websocket_router,
    ]:
        app.include_router(router, prefix="/api")

    # 配置 CORS 中间件
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    # 注册异常处理器
    @app.exception_handler(BaseAppException)
    async def app_exception_handler(request: Request, exc: BaseAppException):
        """处理自定义业务异常"""
        status_code = get_http_status(exc.error_code)
        response_content = error_response(
            code=exc.error_code.value,
            message=exc.message,
            data={"detail": exc.detail},
        )
        logger.warning(f"Business exception: {exc.message}, detail: {exc.detail}")
        return JSONResponse(status_code=status_code, content=response_content.model_dump())

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        """处理未捕获的系统异常"""
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        response_content = error_response(
            code=90300,
            message="Internal Server Error",
            data={"detail": str(exc)} if settings.debug else None,
        )
        return JSONResponse(status_code=500, content=response_content.model_dump())

    return app


app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=settings.port,
        reload=settings.debug,
    )
