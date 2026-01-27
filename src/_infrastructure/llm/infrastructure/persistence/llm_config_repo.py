"""LLM 配置 Repository"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src._infrastructure.database import async_session
from src._infrastructure.llm.domain.entities import LLMConfig


class LLMConfigRepo:
    def __init__(self, db: AsyncSession | None = None):
        self._db = db

    async def get_by_name(self, name: str) -> Optional[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.name == name, LLMConfig.is_deleted == False
        )
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_by_id(self, config_id: str) -> Optional[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.config_id == config_id, LLMConfig.is_deleted == False
        )
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_default(self) -> Optional[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.is_default == True,
            LLMConfig.is_enabled == True,
            LLMConfig.is_deleted == False,
        )
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalar_one_or_none()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def list_all(self, enabled_only: bool = True) -> List[LLMConfig]:
        stmt = select(LLMConfig).where(LLMConfig.is_deleted == False)
        if enabled_only:
            stmt = stmt.where(LLMConfig.is_enabled == True)
        stmt = stmt.order_by(LLMConfig.is_default.desc(), LLMConfig.name)
        
        if self._db:
            result = await self._db.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def list_by_category(
            self, category: str, enabled_only: bool = True
    ) -> List[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.category == category, LLMConfig.is_deleted == False
        )
        if enabled_only:
            stmt = stmt.where(LLMConfig.is_enabled == True)
        stmt = stmt.order_by(LLMConfig.is_default.desc(), LLMConfig.name)
        
        if self._db:
            result = await self._db.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def get_by_model(self, model: str) -> Optional[LLMConfig]:
        """根据 model 名称查询默认配置"""
        stmt = select(LLMConfig).where(
            LLMConfig.model == model,
            LLMConfig.is_enabled == True,
            LLMConfig.is_deleted == False,
        ).order_by(LLMConfig.is_default.desc())
        
        if self._db:
            result = await self._db.execute(stmt)
            return result.scalars().first()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalars().first()

    async def list_by_model(self, model: str) -> List[LLMConfig]:
        """获取模型的所有可用配置（按 is_default DESC 排序）"""
        stmt = select(LLMConfig).where(
            LLMConfig.model == model,
            LLMConfig.is_enabled == True,
            LLMConfig.is_deleted == False,
        ).order_by(LLMConfig.is_default.desc(), LLMConfig.id)
        
        if self._db:
            result = await self._db.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def list_by_provider(
            self, provider: str, enabled_only: bool = True
    ) -> List[LLMConfig]:
        stmt = select(LLMConfig).where(
            LLMConfig.provider == provider, LLMConfig.is_deleted == False
        )
        if enabled_only:
            stmt = stmt.where(LLMConfig.is_enabled == True)
        stmt = stmt.order_by(LLMConfig.is_default.desc(), LLMConfig.name)
        
        if self._db:
            result = await self._db.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def create(self, config: LLMConfig) -> LLMConfig:
        if self._db:
            self._db.add(config)
            await self._db.flush()
            await self._db.refresh(config)
            return config
            
        async with async_session() as session:
            session.add(config)
            await session.commit()
            await session.refresh(config)
            return config

    async def update(self, config: LLMConfig) -> LLMConfig:
        if self._db:
            self._db.add(config)
            await self._db.flush()
            await self._db.refresh(config)
            return config
            
        async with async_session() as session:
            session.add(config)
            await session.commit()
            await session.refresh(config)
            return config

    async def clear_default(self) -> None:
        stmt = select(LLMConfig).where(
            LLMConfig.is_default == True, LLMConfig.is_deleted == False
        )
        
        if self._db:
            result = await self._db.execute(stmt)
            configs = result.scalars().all()
            for cfg in configs:
                cfg.is_default = False
                self._db.add(cfg)
            await self._db.flush()
            return
            
        async with async_session() as session:
            result = await session.execute(stmt)
            configs = result.scalars().all()
            for cfg in configs:
                cfg.is_default = False
                session.add(cfg)
            await session.commit()


# 全局单例
llm_config_repo = LLMConfigRepo()
