"""记忆冲突检测领域服务

领域服务封装跨实体的业务逻辑，无状态。
"""
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .memory import Memory


class ConflictType(str, Enum):
    """冲突类型"""

    HIGH_SIMILARITY = "high_similarity"  # 高度相似
    ENTITY_CONFLICT = "entity_conflict"  # 实体冲突
    CONTRADICTION = "contradiction"  # 矛盾
    DUPLICATE = "duplicate"  # 重复


class ResolutionAction(str, Enum):
    """冲突解决动作"""

    SUPERSEDE = "supersede"  # 替代
    DISCARD = "discard"  # 丢弃新记忆
    COEXIST = "coexist"  # 共存（标记版本）
    MERGE = "merge"  # 合并


@dataclass
class MemoryConflict:
    """记忆冲突

    表示检测到的冲突。
    """

    conflict_type: ConflictType
    existing_memory: "Memory"
    similarity: float | None = None  # 相似度分数
    conflicting_entities: list[str] | None = None  # 冲突的实体


@dataclass
class ConflictResolution:
    """冲突解决方案"""

    action: ResolutionAction
    winner: "Memory | None" = None  # 保留的记忆
    loser: "Memory | None" = None  # 被替代的记忆
    reason: str = ""

    @classmethod
    def supersede(cls, winner: "Memory", loser: "Memory") -> "ConflictResolution":
        """替代方案"""
        return cls(
            action=ResolutionAction.SUPERSEDE,
            winner=winner,
            loser=loser,
            reason=f"新记忆置信度更高 ({winner.confidence.value:.2f} > {loser.confidence.value:.2f})",
        )

    @classmethod
    def discard(cls, new_memory: "Memory") -> "ConflictResolution":
        """丢弃方案"""
        return cls(
            action=ResolutionAction.DISCARD,
            loser=new_memory,
            reason="已有更高置信度的相似记忆",
        )

    @classmethod
    def coexist(
        cls, new_memory: "Memory", existing_memory: "Memory"
    ) -> "ConflictResolution":
        """共存方案"""
        return cls(
            action=ResolutionAction.COEXIST,
            winner=new_memory,
            reason="不同版本的记忆可以共存",
        )


class ConflictDetectionService:
    """冲突检测领域服务

    职责: 检测记忆冲突并提供解决策略。

    业务规则:
    1. 相似度 > 0.9 = 高度相似
    2. 相同实体 + 不同内容 = 潜在冲突
    3. 置信度更高的记忆优先保留
    """

    SIMILARITY_THRESHOLD_HIGH = 0.9  # 高相似度阈值
    SIMILARITY_THRESHOLD_MEDIUM = 0.7  # 中等相似度阈值
    SIMILARITY_THRESHOLD_LOW = 0.5  # 低相似度阈值

    async def detect_conflicts(
        self,
        new_memory: "Memory",
        existing_memories: list["Memory"],
    ) -> list[MemoryConflict]:
        """检测冲突

        Args:
            new_memory: 新记忆
            existing_memories: 已有记忆列表

        Returns:
            冲突列表
        """
        conflicts = []

        for existing in existing_memories:
            # 规则1: 内容相似度检测
            similarity = self._calculate_similarity(
                new_memory.content, existing.content
            )

            if similarity > self.SIMILARITY_THRESHOLD_HIGH:
                conflicts.append(
                    MemoryConflict(
                        conflict_type=ConflictType.HIGH_SIMILARITY,
                        existing_memory=existing,
                        similarity=similarity,
                    )
                )
                continue  # 高相似度已经是明确冲突，不需要再检查其他规则

            # 规则2: 实体冲突检测
            common_entities = self._find_common_entities(
                new_memory.entities, existing.entities
            )

            if common_entities and similarity < self.SIMILARITY_THRESHOLD_MEDIUM:
                # 有共同实体，但内容不相似 -> 可能是矛盾
                conflicts.append(
                    MemoryConflict(
                        conflict_type=ConflictType.ENTITY_CONFLICT,
                        existing_memory=existing,
                        conflicting_entities=common_entities,
                    )
                )

        return conflicts

    def resolve_conflict(
        self,
        conflict: MemoryConflict,
        new_memory: "Memory",
    ) -> ConflictResolution:
        """解决冲突

        策略:
        1. HIGH_SIMILARITY -> 合并 (保留置信度更高的)
        2. ENTITY_CONFLICT -> 共存 (标记版本)
        3. CONTRADICTION -> 保留置信度更高的
        4. DUPLICATE -> 丢弃新记忆

        Args:
            conflict: 冲突
            new_memory: 新记忆

        Returns:
            冲突解决方案
        """
        existing = conflict.existing_memory

        if conflict.conflict_type == ConflictType.HIGH_SIMILARITY:
            # 高度相似 -> 保留置信度更高的
            if new_memory.confidence.value > existing.confidence.value:
                return ConflictResolution.supersede(winner=new_memory, loser=existing)
            else:
                return ConflictResolution.discard(new_memory)

        elif conflict.conflict_type == ConflictType.ENTITY_CONFLICT:
            # 实体冲突 -> 共存（可能是不同方面的信息）
            return ConflictResolution.coexist(new_memory, existing)

        elif conflict.conflict_type == ConflictType.CONTRADICTION:
            # 矛盾 -> 保留置信度和重要性更高的
            new_score = new_memory.confidence.value + new_memory.importance.value
            existing_score = existing.confidence.value + existing.importance.value

            if new_score > existing_score:
                return ConflictResolution.supersede(winner=new_memory, loser=existing)
            else:
                return ConflictResolution.discard(new_memory)

        elif conflict.conflict_type == ConflictType.DUPLICATE:
            # 重复 -> 丢弃新记忆
            return ConflictResolution.discard(new_memory)

        else:
            # 默认：共存
            return ConflictResolution.coexist(new_memory, existing)

    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """计算文本相似度

        简单实现：基于字符级Jaccard相似度
        生产环境应使用更复杂的算法（如余弦相似度、编辑距离等）

        Args:
            text1: 文本1
            text2: 文本2

        Returns:
            相似度分数 (0.0 ~ 1.0)
        """
        if not text1 or not text2:
            return 0.0

        # 简单的字符级Jaccard相似度
        set1 = set(text1.lower())
        set2 = set(text2.lower())

        intersection = len(set1 & set2)
        union = len(set1 | set2)

        if union == 0:
            return 0.0

        return intersection / union

    def _find_common_entities(
        self, entities1: list, entities2: list
    ) -> list[str]:
        """查找共同实体

        Args:
            entities1: 实体列表1
            entities2: 实体列表2

        Returns:
            共同实体的entity_uid列表
        """
        uids1 = {e.entity_uid for e in entities1}
        uids2 = {e.entity_uid for e in entities2}

        common = uids1 & uids2
        return list(common)

    def should_reject_low_quality_memory(self, memory: "Memory") -> bool:
        """是否应该拒绝低质量记忆

        业务规则:
        - 置信度 < 0.3 且 重要性 < 0.3 -> 拒绝

        Args:
            memory: 记忆

        Returns:
            是否应该拒绝
        """
        return memory.confidence.is_low() and memory.importance.is_low()
