"""记忆反思器"""
from __future__ import annotations

import json
from datetime import datetime
from typing import TYPE_CHECKING

from src._infrastructure.llm.application.client import model_client
from src._shared.utils.logger import get_logger
from .conflict import ConflictDetector
from .prompts import MEMORY_MERGE_PROMPT
from ...types import ConflictType

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
    from ..persistence.models import Memory
    from ..persistence import MemoryRepo

logger = get_logger(__name__)


class MemoryReflector:
    """记忆反思器 - 处理冲突、合并、衰减"""

    def __init__(
            self,
            llm_model: str | None = None,
            decay_days: int = 30,
            decay_factor: float = 0.9,
            min_importance: float = 0.1
    ):
        self._llm_model = llm_model
        self._conflict_detector = ConflictDetector(llm_model)
        self._decay_days = decay_days
        self._decay_factor = decay_factor
        self._min_importance = min_importance

    async def check_and_handle_conflict(
            self,
            new_content: str,
            new_memory_type: str,
            user_id: str | None,
            db: "AsyncSession"
    ) -> dict:
        """检测冲突并返回处理建议
        
        Returns:
            {
                "has_conflict": bool,
                "action": "save" | "skip" | "supersede",
                "supersede_id": str | None,
                "adjusted_importance": float | None
            }
        """
        from ..persistence import MemoryRepo

        repo = MemoryRepo(db)
        similar_memories = await repo.find_similar_by_content(
            content=new_content,
            user_id=user_id,
            limit=5
        )

        if not similar_memories:
            return {"has_conflict": False, "action": "save"}

        conflicts = await self._conflict_detector.detect(
            new_content=new_content,
            existing_memories=similar_memories,
            use_llm=self._llm_model is not None
        )

        if not conflicts:
            return {"has_conflict": False, "action": "save"}

        primary_conflict = conflicts[0]

        if primary_conflict.conflict_type == ConflictType.DUPLICATE:
            if primary_conflict.similarity_score > 0.8:
                logger.info(f"检测到重复记忆，跳过: {primary_conflict.existing_memory_id}")
                return {
                    "has_conflict": True,
                    "action": "skip",
                    "reason": "duplicate"
                }

        if primary_conflict.conflict_type == ConflictType.UPDATE:
            if primary_conflict.suggestion == "supersede":
                logger.info(f"检测到更新，将取代: {primary_conflict.existing_memory_id}")
                return {
                    "has_conflict": True,
                    "action": "supersede",
                    "supersede_id": primary_conflict.existing_memory_id
                }

        if primary_conflict.conflict_type == ConflictType.CONTRADICTION:
            logger.info(f"检测到矛盾记忆，降低旧记忆重要性")
            return {
                "has_conflict": True,
                "action": "save",
                "degrade_id": primary_conflict.existing_memory_id
            }

        return {"has_conflict": False, "action": "save"}

    async def merge_memories(
            self,
            memory1: "Memory",
            memory2: "Memory"
    ) -> dict:
        """合并两条记忆"""
        if not self._llm_model:
            return {
                "content": f"{memory1.content}；{memory2.content}",
                "confidence": max(memory1.confidence, memory2.confidence),
                "importance": max(memory1.importance, memory2.importance)
            }

        from src._infrastructure.llm import LLMRequest
        from src._shared.domain import ChatMessage

        prompt = MEMORY_MERGE_PROMPT.format(
            memory1=memory1.content,
            memory2=memory2.content
        )

        request = LLMRequest(
            model=self._llm_model,
            messages=[ChatMessage.user(prompt)],
            temperature=0.3,
        )

        try:
            response = await model_client.chat(request)
            content = response.content.strip()

            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            result = json.loads(content)
            return {
                "content": result.get("content", f"{memory1.content}；{memory2.content}"),
                "confidence": float(result.get("confidence", max(memory1.confidence, memory2.confidence))),
                "importance": float(result.get("importance", max(memory1.importance, memory2.importance)))
            }

        except Exception as e:
            logger.error(f"记忆合并失败: {e}")
            return {
                "content": f"{memory1.content}；{memory2.content}",
                "confidence": max(memory1.confidence, memory2.confidence),
                "importance": max(memory1.importance, memory2.importance)
            }

    async def decay_memories(self, db: "AsyncSession") -> int:
        """衰减长期未访问的记忆"""
        from ..persistence import MemoryRepo

        repo = MemoryRepo(db)
        count = await repo.decay_importance(
            days_threshold=self._decay_days,
            decay_factor=self._decay_factor,
            min_importance=self._min_importance
        )

        if count > 0:
            logger.info(f"衰减了 {count} 条记忆的重要性")

        return count

    def calculate_decay(
            self,
            importance: float,
            last_accessed: datetime | None,
            access_count: int
    ) -> float:
        """计算单条记忆的衰减后重要性
        
        混合衰减策略：
        - 时间衰减：超过阈值天数后开始衰减
        - 访问衰减：访问次数越少衰减越多
        """
        now = datetime.now()

        if last_accessed is None:
            days_since_access = 999
        else:
            days_since_access = (now - last_accessed).days

        if days_since_access <= self._decay_days:
            time_factor = 1.0
        else:
            extra_days = days_since_access - self._decay_days
            time_factor = self._decay_factor ** (extra_days / 30)

        if access_count >= 10:
            access_factor = 1.0
        elif access_count >= 5:
            access_factor = 0.95
        elif access_count >= 1:
            access_factor = 0.9
        else:
            access_factor = 0.8

        decayed = importance * time_factor * access_factor
        return max(self._min_importance, decayed)
