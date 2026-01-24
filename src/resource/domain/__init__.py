"""Resource Domain 层"""
# 领域实体从 infrastructure 重新导出以保持向后兼容
from src.resource.infrastructure.persistence.models import Resource, ResourceType

__all__ = ["Resource", "ResourceType"]
