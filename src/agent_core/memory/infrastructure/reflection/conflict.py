"""冲突检测"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Sequence

from src._infrastructure.llm.application.client import model_client
from src._shared.utils.logger import get_logger
from .prompts import CONFLICT_DETECTION_PROMPT
from ..persistence.models import Memory
from ...types import ConflictType, ConflictResult

logger = get_logger(__name__)


@dataclass
class ConflictSuggestion:
    """冲突处理建议"""
    conflict: ConflictResult
    action: str


class ConflictDetector:
    """冲突检测器"""

    def __init__(self, llm_model: str | None = None):
        self._llm_model = llm_model

    async def detect(
            self,
            new_content: str,
            existing_memories: Sequence[Memory],
            use_llm: bool = True
    ) -> list[ConflictResult]:
        """检测新记忆与现有记忆的冲突"""
        if not existing_memories:
            return []

        if use_llm and self._llm_model:
            return await self._detect_with_llm(new_content, existing_memories)
        else:
            return self._detect_simple(new_content, existing_memories)

    def _detect_simple(
            self,
            new_content: str,
            existing_memories: Sequence[Memory]
    ) -> list[ConflictResult]:
        """简单的文本相似度检测"""
        conflicts = []
        new_words = set(new_content.lower().split())

        for memory in existing_memories:
            existing_words = set(memory.content.lower().split())

            if not new_words or not existing_words:
                continue

            intersection = new_words & existing_words
            union = new_words | existing_words
            jaccard = len(intersection) / len(union) if union else 0

            if jaccard > 0.7:
                conflicts.append(ConflictResult(
                    conflict_type=ConflictType.DUPLICATE,
                    existing_memory_id=memory.memory_id,
                    existing_content=memory.content,
                    similarity_score=jaccard,
                    suggestion="discard_new"
                ))
            elif jaccard > 0.4:
                conflicts.append(ConflictResult(
                    conflict_type=ConflictType.UPDATE,
                    existing_memory_id=memory.memory_id,
                    existing_content=memory.content,
                    similarity_score=jaccard,
                    suggestion="supersede"
                ))

        return conflicts

    async def _detect_with_llm(
            self,
            new_content: str,
            existing_memories: Sequence[Memory]
    ) -> list[ConflictResult]:
        """使用 LLM 检测冲突"""
        from src._infrastructure.llm import LLMRequest
        from src._shared.domain import ChatMessage

        existing_list = "\n".join([
            f"[{i}] {m.content}"
            for i, m in enumerate(existing_memories)
        ])

        prompt = CONFLICT_DETECTION_PROMPT.format(
            new_memory=new_content,
            existing_memories=existing_list
        )

        request = LLMRequest(
            model=self._llm_model,
            messages=[ChatMessage.user(prompt)],
            temperature=0.2,
        )

        try:
            response = await model_client.chat(request)
            content = response.content.strip()

            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            raw_conflicts = json.loads(content)
            return self._parse_conflicts(raw_conflicts, existing_memories)

        except Exception as e:
            logger.error(f"冲突检测 LLM 调用失败: {e}")
            return self._detect_simple(new_content, existing_memories)

    def _parse_conflicts(
            self,
            raw_list: list[dict],
            existing_memories: Sequence[Memory]
    ) -> list[ConflictResult]:
        """解析 LLM 返回的冲突列表"""
        conflicts = []
        memory_list = list(existing_memories)

        for item in raw_list:
            try:
                idx = item.get("existing_index", 0)
                if idx >= len(memory_list):
                    continue

                memory = memory_list[idx]

                conflict_type_str = item.get("conflict_type", "update")
                try:
                    conflict_type = ConflictType(conflict_type_str)
                except ValueError:
                    conflict_type = ConflictType.UPDATE

                conflicts.append(ConflictResult(
                    conflict_type=conflict_type,
                    existing_memory_id=memory.memory_id,
                    existing_content=memory.content,
                    similarity_score=float(item.get("similarity", 0.5)),
                    suggestion=item.get("suggestion", "keep_both")
                ))

            except Exception as e:
                logger.warning(f"解析冲突失败: {e}")
                continue

        return conflicts
