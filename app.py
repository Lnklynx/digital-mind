import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.chat.api import router as chat_router
from src.conversation.api import router as conversation_router
from src.knowledge.api import knowledge_router, document_router, vector_store_router
from src.resource.api import router as resource_router
from src.speech.api import router as speech_router
from src.tools.api import router as tools_router
from src.usage.api import router as usage_router
from src.cowork.infrastructure.api import router as cowork_router
from src.websocket.api import router as websocket_router

from src._interfaces.api.dependencies import (
    get_event_persistence_service,
    get_storage,
    get_websocket_services,
)
from src._shared.kernel.responses import error_response
from src._shared.kernel.error_codes import get_http_status
from src._shared.kernel.exceptions import BaseAppException
from src._shared.tracing import init_tracing
from src._infrastructure.config import get_settings
from src._infrastructure.persistence import init_db
from src._shared.utils.logger import configure_sqlalchemy_logging, get_logger, setup_logger

settings = get_settings()

# 初始化日志
setup_logger("digital-mind", level=logging.INFO, log_dir=settings.log_dir)
configure_sqlalchemy_logging(level=logging.WARNING)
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

    # 初始化事件持久化服务
    get_event_persistence_service()
    logger.info("事件持久化服务已初始化")

    # 初始化对象存储和模型客户端
    storage = get_storage()
    logger.info(f"对象存储已初始化: {settings.storage_type}")

    from src.llm import get_model_client
    get_model_client(storage=storage)
    logger.info("模型客户端已初始化")

    # 初始化 WebSocket 服务并启动清理任务
    connection_service, _, _ = get_websocket_services()
    connection_service.start_cleanup_task()
    logger.info("WebSocket 服务已初始化")

    yield

    # 停止 WebSocket 清理任务
    connection_service.stop_cleanup_task()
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
        cowork_router,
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
        logging.warning(f"Business exception: {exc.message}, detail: {exc.detail}")
        return JSONResponse(status_code=status_code, content=response_content.model_dump())

    @app.exception_handler(Exception)
    async def generic_exception_handler(request: Request, exc: Exception):
        """处理未捕获的系统异常"""
        logging.error(f"Unhandled exception: {exc}", exc_info=True)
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
