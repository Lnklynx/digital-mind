"""记忆提取器"""
from __future__ import annotations

import json
from dataclasses import dataclass

from src._infrastructure.llm import LLMRequest
from src._infrastructure.llm.application.client import model_client
from src._shared.domain import ChatMessage
from src._shared.utils.logger import get_logger
from .prompts import MEMORY_EXTRACTION_PROMPT
from ...types import MemoryType, EntityType

logger = get_logger(__name__)


@dataclass
class ExtractedEntity:
    """提取的实体"""
    name: str
    entity_type: str
    description: str | None = None


@dataclass
class ExtractedMemory:
    """提取的记忆"""
    content: str
    memory_type: str
    confidence: float
    importance: float
    entities: list[ExtractedEntity]
    action: str = "add"  # add, update, skip
    target_id: str | None = None  # update/skip 时指定目标记忆 ID
    skip_reason: str | None = None  # skip 时的原因


class MemoryExtractor:
    """记忆提取器"""

    def __init__(self, llm_model: str | None = None):
        self._llm_model = llm_model

    async def extract(
            self,
            messages: list[dict],
            existing_memories: list[dict] | None = None
    ) -> list[ExtractedMemory]:
        """从对话中提取记忆

        Args:
            messages: 对话消息列表
            existing_memories: 用户已有的记忆列表，格式为 [{"id": "...", "content": "...", "type": "..."}]
        """
        if not self._llm_model:
            logger.warning("LLM 未配置，跳过记忆提取")
            return []

        conversation_text = self._format_conversation(messages)
        if not conversation_text:
            return []

        existing_text = self._format_existing_memories(existing_memories)
        raw_memories = await self._call_llm(conversation_text, existing_text)
        return self._parse_memories(raw_memories)

    def _format_conversation(self, messages: list[dict]) -> str:
        """格式化对话为文本"""
        lines = []
        for msg in messages:
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            if content and role in ("user", "assistant"):
                lines.append(f"{role}: {content}")
        return "\n".join(lines)

    def _format_existing_memories(self, memories: list[dict] | None) -> str:
        """格式化已有记忆为文本"""
        if not memories:
            return "（暂无已有记忆）"

        lines = []
        for m in memories:
            memory_id = m.get("id", "")
            content = m.get("content", "")
            memory_type = m.get("type", "")
            lines.append(f"- [{memory_id}] ({memory_type}) {content}")
        return "\n".join(lines)

    async def _call_llm(self, conversation: str, existing_memories: str) -> list[dict]:
        """调用 LLM 提取记忆"""
        prompt = MEMORY_EXTRACTION_PROMPT.format(
            conversation=conversation,
            existing_memories=existing_memories
        )
        request = LLMRequest(
            model=self._llm_model,
            messages=[ChatMessage.user(prompt)],
            temperature=0.3,
        )

        try:
            response = await model_client.chat(request)
            content = response.content.strip()
            if not content:
                logger.warning("记忆提取 LLM 返回空内容")
                return []
            return json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(f"记忆提取 LLM 返回非 JSON 格式: {e}, content: {content[:200]}...")
            return []
        except Exception as e:
            logger.error(f"记忆提取 LLM 调用失败: {e}")
            return []

    def _parse_memories(self, raw_list: list[dict]) -> list[ExtractedMemory]:
        """解析 LLM 返回的记忆列表"""
        memories = []

        for item in raw_list:
            try:
                action = item.get("action", "add")
                if action not in ("add", "update", "skip"):
                    action = "add"

                # skip 类型只需要 target_id 和 reason
                if action == "skip":
                    memories.append(ExtractedMemory(
                        content="",
                        memory_type="",
                        confidence=0.0,
                        importance=0.0,
                        entities=[],
                        action="skip",
                        target_id=item.get("target_id"),
                        skip_reason=item.get("reason")
                    ))
                    continue

                memory_type = item.get("type", "world")
                if memory_type not in [t.value for t in MemoryType]:
                    memory_type = MemoryType.WORLD.value

                confidence = float(item.get("confidence", 0.8))
                confidence = max(0.0, min(1.0, confidence))

                importance = float(item.get("importance", 0.5))
                importance = max(0.0, min(1.0, importance))

                entities = []
                for e in item.get("entities", []):
                    entity_type = e.get("type", "other")
                    if entity_type not in [t.value for t in EntityType]:
                        entity_type = EntityType.OTHER.value

                    entities.append(ExtractedEntity(
                        name=e.get("name", ""),
                        entity_type=entity_type,
                        description=e.get("description")
                    ))

                entities = [e for e in entities if e.name]

                content = item.get("content", "")
                if not content:
                    continue

                memories.append(ExtractedMemory(
                    content=content,
                    memory_type=memory_type,
                    confidence=confidence,
                    importance=importance,
                    entities=entities,
                    action=action,
                    target_id=item.get("target_id")
                ))

            except Exception as e:
                logger.warning(f"解析记忆失败: {e}, item: {item}")
                continue

        return memories
