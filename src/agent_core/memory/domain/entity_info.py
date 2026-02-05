"""实体信息值对象"""
from dataclasses import dataclass


@dataclass(frozen=True)
class EntityInfo:
    """实体信息（用于创建实体）

    这是一个纯粹的数据传输对象，用于在应用层传递实体信息到仓储层。
    与 EntityLink 不同，EntityInfo 不包含 entity_id，因为 ID 是在仓储层生成的。
    """
    name: str  # 实体名称
    entity_type: str  # 实体类型：person, project, technology, concept, organization, other
    description: str | None = None  # 实体描述（简洁的说明）
    relation_type: str = "context"  # 关系类型：subject, object, context

    def __post_init__(self):
        if not self.name:
            raise ValueError("name 不能为空")
        if not self.entity_type:
            raise ValueError("entity_type 不能为空")
