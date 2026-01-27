import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler
from typing import Optional


class ColoredFormatter(logging.Formatter):
    """带颜色的日志格式化器"""

    COLORS = {
        'DEBUG': '\033[36m',  # 青色
        'INFO': '\033[32m',  # 绿色
        'WARNING': '\033[33m',  # 黄色
        'ERROR': '\033[31m',  # 红色
        'CRITICAL': '\033[35m',  # 紫色
    }
    RESET = '\033[0m'

    def format(self, record):
        log_color = self.COLORS.get(record.levelname, self.RESET)
        record.levelname = f"{log_color}{record.levelname}{self.RESET}"
        return super().format(record)


def parse_log_level(level_str: str) -> int:
    """解析日志级别字符串为 logging 级别常量"""
    level_map = {
        'DEBUG': logging.DEBUG,
        'INFO': logging.INFO,
        'WARNING': logging.WARNING,
        'WARN': logging.WARNING,
        'ERROR': logging.ERROR,
        'CRITICAL': logging.CRITICAL,
    }
    return level_map.get(level_str.upper(), logging.INFO)


def setup_logger(
        name: str = "digital-mind",
        level: int = logging.INFO,
        enable_color: bool = True,
        log_dir: Optional[str] = None,
) -> logging.Logger:
    """配置日志系统"""
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 确保日志传播到根 logger，这样 SQLAlchemy 等子 logger 的日志也能被捕获
    logger.propagate = True

    # 避免重复添加处理器（检查根 logger）
    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # 检查是否已经有控制台处理器
    has_console_handler = any(
        isinstance(h, logging.StreamHandler) and h.stream == sys.stdout
        for h in root_logger.handlers
    )

    if log_dir:
        # 检查是否已经添加了文件处理器（通过检查是否有 RotatingFileHandler）
        log_path = Path(log_dir).resolve()
        existing_file_handlers = [
            h for h in root_logger.handlers
            if isinstance(h, RotatingFileHandler)
        ]
        # 检查是否有相同目录的文件处理器
        if existing_file_handlers:
            for handler in existing_file_handlers:
                try:
                    handler_path = Path(handler.baseFilename).parent.resolve()
                    if handler_path == log_path:
                        # 如果已经配置过文件处理器，直接返回
                        return logger
                except (AttributeError, OSError):
                    continue

    # 控制台处理器
    if not has_console_handler:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)

        # 统一使用管道符分隔的格式
        log_format = '%(asctime)s | %(levelname)s | %(name)s | %(filename)s:%(lineno)d | %(message)s'

        if enable_color and sys.stdout.isatty():
            console_formatter = ColoredFormatter(
                log_format,
                datefmt='%Y-%m-%d %H:%M:%S'
            )
        else:
            console_formatter = logging.Formatter(
                log_format,
                datefmt='%Y-%m-%d %H:%M:%S'
            )

        console_handler.setFormatter(console_formatter)
        # 添加到根 logger，这样所有子 logger 的日志都会输出到控制台
        root_logger.addHandler(console_handler)

    # 文件处理器配置
    if log_dir:
        log_path = Path(log_dir)
        log_path.mkdir(parents=True, exist_ok=True)

        file_formatter = logging.Formatter(
            '%(asctime)s | %(levelname)s | %(name)s | %(filename)s:%(lineno)d | %(funcName)s | %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

        app_handler = RotatingFileHandler(
            log_path / "app.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8'
        )
        app_handler.setLevel(level)
        app_handler.setFormatter(file_formatter)
        root_logger.addHandler(app_handler)

        # LLM 专用日志处理器
        llm_handler = RotatingFileHandler(
            log_path / "llm.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding='utf-8'
        )
        llm_handler.setLevel(logging.INFO)
        llm_handler.setFormatter(file_formatter)
        # 修正过滤器：匹配 LLM 相关模块（包括 src._infrastructure.llm）
        llm_handler.addFilter(lambda record: 'llm' in record.name.lower())
        root_logger.addHandler(llm_handler)

    return logger


# 创建默认日志实例
default_logger = setup_logger()


def configure_sqlalchemy_logging(level: int = logging.WARNING):
    """配置 SQLAlchemy 日志级别，避免输出过多 SQL 语句"""
    # 控制 SQLAlchemy 引擎日志
    sqlalchemy_engine_logger = logging.getLogger('sqlalchemy.engine')
    sqlalchemy_engine_logger.setLevel(level)

    sqlalchemy_pool_logger = logging.getLogger('sqlalchemy.pool')
    sqlalchemy_pool_logger.setLevel(level)

    sqlalchemy_dialects_logger = logging.getLogger('sqlalchemy.dialects')
    sqlalchemy_dialects_logger.setLevel(level)

    # 为 SQLAlchemy 日志也应用统一格式
    sqlalchemy_logger = logging.getLogger('sqlalchemy')
    sqlalchemy_logger.setLevel(level)


def get_logger(name: Optional[str] = None) -> logging.Logger:
    """获取日志实例"""
    if name:
        return logging.getLogger(name)

    # 获取调用者的模块名
    import inspect
    frame = inspect.currentframe().f_back
    module_name = frame.f_globals.get('__name__', 'digital-mind')
    return logging.getLogger(module_name)
