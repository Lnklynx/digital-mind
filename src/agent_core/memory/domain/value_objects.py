"""Memory模块值对象

值对象是不可变的、通过值相等比较的对象。
"""
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


@dataclass(frozen=True)
class Confidence:
    """置信度值对象

    业务规则: 0.0 ~ 1.0
    - 0.8 ~ 1.0: 高置信度
    - 0.3 ~ 0.8: 中等置信度
    - 0.0 ~ 0.3: 低置信度
    """

    value: float

    def __post_init__(self):
        if not 0.0 <= self.value <= 1.0:
            raise ValueError(f"置信度必须在0.0~1.0之间: {self.value}")

    def is_high(self) -> bool:
        """是否高置信度"""
        return self.value >= 0.8

    def is_medium(self) -> bool:
        """是否中等置信度"""
        return 0.3 <= self.value < 0.8

    def is_low(self) -> bool:
        """是否低置信度"""
        return self.value < 0.3

    def decay(self, factor: float) -> "Confidence":
        """衰减置信度

        Args:
            factor: 衰减因子 (0.0 ~ 1.0)

        Returns:
            新的Confidence对象
        """
        if not 0.0 <= factor <= 1.0:
            raise ValueError(f"衰减因子必须在0.0~1.0之间: {factor}")

        new_value = max(0.0, self.value - factor)
        return Confidence(new_value)


@dataclass(frozen=True)
class Importance:
    """重要性值对象

    业务规则: 0.0 ~ 1.0
    - 0.9 ~ 1.0: 关键重要
    - 0.7 ~ 0.9: 高重要
    - 0.3 ~ 0.7: 中等重要
    - 0.0 ~ 0.3: 低重要
    """

    value: float

    def __post_init__(self):
        if not 0.0 <= self.value <= 1.0:
            raise ValueError(f"重要性必须在0.0~1.0之间: {self.value}")

    def is_critical(self) -> bool:
        """是否关键重要"""
        return self.value >= 0.9

    def is_high(self) -> bool:
        """是否高重要"""
        return 0.7 <= self.value < 0.9

    def is_medium(self) -> bool:
        """是否中等重要"""
        return 0.3 <= self.value < 0.7

    def is_low(self) -> bool:
        """是否低重要"""
        return self.value < 0.3


@dataclass(frozen=True)
class EntityLink:
    """实体链接值对象

    表示记忆与实体之间的关联关系。
    """

    entity_uid: str  # 实体唯一标识
    entity_type: str  # 实体类型: person, organization, concept, etc.
    entity_value: str  # 实体值/名称
    relation_type: str = "context"  # 关系类型: subject, object, context

    def __post_init__(self):
        if not self.entity_uid:
            raise ValueError("entity_uid不能为空")
        if not self.entity_type:
            raise ValueError("entity_type不能为空")
        if not self.entity_value:
            raise ValueError("entity_value不能为空")

    def is_subject(self) -> bool:
        """是否为主语关系"""
        return self.relation_type == "subject"

    def is_object(self) -> bool:
        """是否为宾语关系"""
        return self.relation_type == "object"

    def is_context(self) -> bool:
        """是否为上下文关系"""
        return self.relation_type == "context"
