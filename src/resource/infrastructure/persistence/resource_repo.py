from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from src._infrastructure.database import async_session
from .models import Resource


class ResourceRepo:
    def __init__(self, session: AsyncSession | None = None):
        self._session = session

    async def create(self, resource: Resource) -> Resource:
        if self._session:
            self._session.add(resource)
            await self._session.commit()
            await self._session.refresh(resource)
            return resource
        
        async with async_session() as session:
            session.add(resource)
            await session.commit()
            await session.refresh(resource)
            return resource

    async def get_by_id(self, file_id: str) -> Resource | None:
        stmt = select(Resource).where(
            Resource.file_id == file_id,
            Resource.is_deleted == False,
        )
        if self._session:
            result = await self._session.execute(stmt)
            return result.scalars().first()
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return result.scalars().first()

    async def get_by_ids(self, file_ids: list[str]) -> list[Resource]:
        if not file_ids:
            return []
        stmt = select(Resource).where(
            Resource.file_id.in_(file_ids),
            Resource.is_deleted == False,
        )
        if self._session:
            result = await self._session.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())

    async def delete(self, resource: Resource):
        if self._session:
            await self._session.delete(resource)
            await self._session.commit()
            return

        async with async_session() as session:
            await session.delete(resource)
            await session.commit()

    async def list_by_user(self, user_id: str | None, limit: int = 100) -> list[Resource]:
        stmt = select(Resource).where(Resource.is_deleted == False)
        if user_id is not None:
            stmt = stmt.where(Resource.user_id == user_id)
        stmt = stmt.limit(limit)
        
        if self._session:
            result = await self._session.execute(stmt)
            return list(result.scalars().all())
            
        async with async_session() as session:
            result = await session.execute(stmt)
            return list(result.scalars().all())


# 全局单例
resource_repo = ResourceRepo()

