from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from .models import Resource


class ResourceRepo:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, resource: Resource) -> Resource:
        self.session.add(resource)
        await self.session.commit()
        await self.session.refresh(resource)
        return resource

    async def get_by_uid(self, resource_uid: str) -> Resource | None:
        stmt = select(Resource).where(Resource.resource_uid == resource_uid)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_uids(self, resource_uids: list[str]) -> list[Resource]:
        if not resource_uids:
            return []
        stmt = select(Resource).where(Resource.resource_uid.in_(resource_uids))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete(self, resource: Resource):
        await self.session.delete(resource)
        await self.session.commit()

    async def list_by_user(self, user_id: int, limit: int = 100) -> list[Resource]:
        stmt = select(Resource).where(Resource.user_id == user_id).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

