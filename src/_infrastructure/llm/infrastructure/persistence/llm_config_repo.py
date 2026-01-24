"""LLM 配置 Repository"""
from __future__ import annotations

from typing import List, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src._infrastructure.llm.domain.entities import LLMConfig


class LLMConfigRepo:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_name(self, name: str) -> Optional[LLMConfig]:
        result = await self.db.execute(
            select(LLMConfig).where(
                LLMConfig.name == name, LLMConfig.is_deleted == False
            )
        )
        return result.scalar_one_or_none()

    async def get_by_uid(self, config_uid: str) -> Optional[LLMConfig]:
        result = await self.db.execute(
            select(LLMConfig).where(
                LLMConfig.config_uid == config_uid, LLMConfig.is_deleted == False
            )
        )
        return result.scalar_one_or_none()

    async def get_default(self) -> Optional[LLMConfig]:
        result = await self.db.execute(
            select(LLMConfig).where(
                LLMConfig.is_default == True,
                LLMConfig.is_enabled == True,
                LLMConfig.is_deleted == False,
            )
        )
        return result.scalar_one_or_none()

    async def list_all(self, enabled_only: bool = True) -> List[LLMConfig]:
        stmt = select(LLMConfig).where(LLMConfig.is_deleted == False)
        if enabled_only:
            stmt = stmt.where(LLMConfig.is_enabled == True)
        stmt = stmt.order_by(LLMConfig.is_default.desc(), LLMConfig.name)
        result = await self.db.execute(stmt)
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
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_by_model(self, model: str) -> Optional[LLMConfig]:
        """根据 model 名称查询默认配置"""
        result = await self.db.execute(
            select(LLMConfig).where(
                LLMConfig.model == model,
                LLMConfig.is_enabled == True,
                LLMConfig.is_deleted == False,
            ).order_by(LLMConfig.is_default.desc())
        )
        return result.scalars().first()

    async def list_by_model(self, model: str) -> List[LLMConfig]:
        """获取模型的所有可用配置（按 is_default DESC 排序）"""
        result = await self.db.execute(
            select(LLMConfig).where(
                LLMConfig.model == model,
                LLMConfig.is_enabled == True,
                LLMConfig.is_deleted == False,
            ).order_by(LLMConfig.is_default.desc(), LLMConfig.id)
        )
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
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def create(self, config: LLMConfig) -> LLMConfig:
        self.db.add(config)
        await self.db.flush()
        await self.db.refresh(config)
        return config

    async def update(self, config: LLMConfig) -> LLMConfig:
        self.db.add(config)
        await self.db.flush()
        await self.db.refresh(config)
        return config

    async def clear_default(self) -> None:
        result = await self.db.execute(
            select(LLMConfig).where(
                LLMConfig.is_default == True, LLMConfig.is_deleted == False
            )
        )
        configs = result.scalars().all()
        for cfg in configs:
            cfg.is_default = False
            self.db.add(cfg)
        await self.db.flush()
