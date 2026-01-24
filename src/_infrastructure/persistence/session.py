"""数据库会话管理"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel, create_engine

from src._infrastructure.config import get_settings
from src._shared.utils.logger import configure_sqlalchemy_logging

_async_engine = None
_AsyncSession = None
_sync_engine = None


def get_sync_engine():
    """惰性创建同步数据库引擎（仅用于数据库初始化）"""
    global _sync_engine
    if _sync_engine is None:
        settings = get_settings()
        url = settings.database_url
        _sync_engine = create_engine(url, echo=False, pool_pre_ping=True)
    return _sync_engine


def init_db() -> None:
    """基于模型创建缺失的数据表（开发阶段使用）"""
    engine = get_sync_engine()
    SQLModel.metadata.create_all(engine)


def get_async_engine():
    """惰性创建异步数据库引擎"""
    global _async_engine
    if _async_engine is None:
        settings = get_settings()
        url = settings.database_url
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        elif url.startswith("sqlite://"):
            url = url.replace("sqlite://", "sqlite+aiosqlite://", 1)

        if settings.debug:
            configure_sqlalchemy_logging(level=logging.INFO)
        else:
            configure_sqlalchemy_logging(level=logging.WARNING)

        _async_engine = create_async_engine(url, echo=False, pool_pre_ping=True)
    return _async_engine


def _get_async_session_maker():
    """获取配置了 expire_on_commit=False 的异步 session_maker"""
    global _AsyncSession
    if _AsyncSession is None:
        engine = get_async_engine()
        _AsyncSession = async_sessionmaker(
            bind=engine, class_=AsyncSession, expire_on_commit=False
        )
    return _AsyncSession


@asynccontextmanager
async def async_session() -> AsyncIterator[AsyncSession]:
    """异步数据库会话上下文管理器（自动管理事务和关闭）"""
    session_maker = _get_async_session_maker()
    session = session_maker()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def create_async_session() -> AsyncSession:
    """创建异步数据库会话"""
    SessionClass = _get_async_session_maker()
    return SessionClass()


async def get_async_session() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖使用的异步数据库会话生成器"""
    async with async_session() as s:
        yield s
