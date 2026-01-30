"""保存对话内容到知识库的工具"""
from __future__ import annotations

import json
import re
from typing import Dict, Any, Optional

from src._infrastructure.database import async_session
from src._infrastructure.llm import LLMRequest
from src._infrastructure.llm.application.client import model_client
from src._shared.domain import ChatMessage
from src._shared.kernel.context_var import get_current_user_id
from src._shared.utils.logger import get_logger
from src.conversation import convo_service
from src.knowledge.application.knowledge_service import create_kb_service, KnowledgeBaseService
from src.knowledge.infrastructure.engine.pipeline import ingestion_pipeline
from src.usage.application.usage_service import usage_service
from ..context import ToolExecutionContext, ToolResult
from ..core.tool import Tool

logger = get_logger(__name__)


class SaveToKnowledgeBaseTool(Tool):
    """将对话内容总结并保存到用户默认知识库"""

    name = "save_to_knowledge_base"
    description = """Summarize and save learning content from the current conversation to the knowledge base.

Use cases:
- Save important learning notes and knowledge points
- Record technical solutions and approaches
- Archive valuable conversation content
- Build personal knowledge system

Features:
- Automatically extracts key knowledge points
- Generates structured Markdown documents
- Intelligent categorization and tagging
- Saves to user's default knowledge base

Note: This tool analyzes the entire conversation history and extracts valuable content for summarization."""

    parameters = {
        "type": "object",
        "properties": {
            "category_hint": {
                "type": "string",
                "description": "Category hint (optional). Suggested knowledge category path, format like 'Tech/Python/Async Programming' or 'Learning/Math/Linear Algebra'. If not provided, the system will automatically determine the category"
            },
            "title_hint": {
                "type": "string",
                "description": "Title hint (optional). Suggested document title. If not provided, the system will automatically generate a title based on the conversation content"
            }
        },
        "required": []
    }

    def __init__(self):
        self.conversation_service = convo_service

    async def execute(
            self,
            category_hint: Optional[str] = None,
            title_hint: Optional[str] = None,
            ctx: ToolExecutionContext | None = None,
            **kwargs,
    ) -> ToolResult:
        conversation_id = ctx.conversation_id if ctx else None
        if not conversation_id:
            return ToolResult(output="错误：无法获取当前对话的UID。")

        logger.info(f"[SaveToKB] conversation_id: {conversation_id}")

        try:
            history = await self.conversation_service.load_history(conversation_id)
            if not history:
                return ToolResult(output="错误：对话历史为空。")

            conversation_text = self._extract_conversation_content(history)

            async with async_session() as db:
                kb_service = create_kb_service(db=db, vector_store=ingestion_pipeline.vector_store)

                # 获取或创建系统默认知识库
                kb = await kb_service.get_or_create_system_kb(user_id=get_current_user_id())

                summary_result = await self._summarize_content(
                    conversation_text=conversation_text,
                    conversation_id=conversation_id,
                    category_hint=category_hint,
                    title_hint=title_hint,
                )

                doc_result = await self._save_document(
                    kb_service=kb_service,
                    kb_id=kb.kb_id,
                    kb_name=kb.name,
                    summary_result=summary_result,
                    conversation_id=conversation_id,
                )

            return ToolResult(output=doc_result)

        except Exception as e:
            logger.error(f"[SaveToKB] 保存失败: {e}", exc_info=True)
            return ToolResult(output=f"保存失败: {str(e)}")

    def _extract_conversation_content(self, history: list["ChatMessage"]) -> str:
        content_parts = []
        for msg in history:
            if msg.role == "system":
                continue
            elif msg.role == "user":
                content = msg.content
                if "</context>" in content:
                    parts = content.split("</context>")
                    if len(parts) > 1:
                        content = parts[-1].strip()
                content_parts.append(f"用户: {content}")
            elif msg.role == "assistant" and msg.content:
                content_parts.append(f"助手: {msg.content}")
        return "\n\n".join(content_parts)

    async def _summarize_content(
            self,
            conversation_text: str,
            conversation_id: str,
            model: Optional[str] = 'qwen3-max',
            category_hint: Optional[str] = None,
            title_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        prompt = self._build_summary_prompt(conversation_text, category_hint, title_hint)

        try:
            request = LLMRequest(
                model=model,
                messages=[ChatMessage.user(prompt)],
            )
            response = await model_client.chat(request)

            if response.usage:
                await usage_service.record(
                    conversation_id=conversation_id,
                    model=model,
                    usage=response.usage,
                    scene="summary"
                )

            result_text = response.content.strip()
            if result_text.startswith("```json"):
                result_text = result_text.replace("```json", "").replace("```", "").strip()
            elif result_text.startswith("```"):
                result_text = result_text.replace("```", "").strip()

            try:
                return json.loads(result_text)
            except json.JSONDecodeError:
                json_match = re.search(r'\{.*\}', result_text, re.DOTALL)
                if json_***REMOVED***
                    return json.loads(json_match.group())
                return self._create_default_summary(conversation_text, title_hint)

        except Exception as e:
            logger.error(f"[SaveToKB] LLM总结失败: {e}", exc_info=True)
            return self._create_default_summary(conversation_text, title_hint)

    def _build_summary_prompt(
            self,
            conversation_text: str,
            category_hint: Optional[str],
            title_hint: Optional[str],
    ) -> str:
        prompt = f"""你是一个专业的知识管理专家，负责将对话内容提炼为高质量的知识库文档。

### 任务目标
请深度分析提供的对话内容，提取具有长期保存价值的知识点。

### 对话上下文
{conversation_text}

### 用户提示
"""
        if category_hint:
            prompt += f"- 建议分类/路径: {category_hint}\n"
        if title_hint:
            prompt += f"- 建议标题: {title_hint}\n"
        if not category_hint and not title_hint:
            prompt += "- 无特殊要求，请根据内容自动判断\n"

        prompt += """
### 总结指南
1. **标题 (title)**：结合用户提示，生成一个精准的名词性标题。
2. **正文 (summary)**：使用 Markdown 编写。必须包含：
   - **核心概念/方案**：清晰的定义或逻辑。
   - **关键步骤/代码**：保留对话中的精华代码或操作流程。
   - **补充说明**：记录对话中解决的关键问题点。
3. **路径规划 (category_path)**：根据内容主题规划分类路径（格式如 "技术/Python/设计模式"）。
4. **知识标签 (tags)**：提取 3-5 个关键词，便于后续检索。

### 输出格式 (严格 JSON)
{
  "title": "文档标题",
  "summary": "遵循上述指南生成的 Markdown 正文",
  "category_path": "完整分类路径",
  "tags": ["标签1", "标签2"],
  "knowledge_points": ["原子化知识点1", "原子化知识点2"]
}"""
        return prompt

    def _create_default_summary(self, conversation_text: str, title_hint: Optional[str]) -> Dict[str, Any]:
        title = title_hint or "对话记录"
        return {
            "title": title,
            "summary": f"# {title}\n\n{conversation_text[:1000]}...",
            "category_path": "未分类",
            "tags": ["对话记录"],
            "knowledge_points": [],
        }

    async def _save_document(
            self,
            kb_service: "KnowledgeBaseService",
            kb_id: str,
            kb_name: str,
            summary_result: Dict[str, Any],
            conversation_id: str,
    ) -> str:
        title = summary_result.get("title", "对话记录")
        summary = summary_result.get("summary", "")
        category_path = summary_result.get("category_path")
        tags = summary_result.get("tags", [])
        knowledge_points = summary_result.get("knowledge_points", [])

        extra = {
            "source": "conversation_summary",
            "conversation_id": conversation_id,
            "category_path": category_path,
            "tags": tags,
            "summary_metadata": {"knowledge_points": knowledge_points},
        }

        doc, chunks_count = await kb_service.process_and_add_document(
            kb_id=kb_id,
            name=title,
            source_type="text",
            content=summary,
            source=f"conversation:{conversation_id}",
        )

        if doc.extra is None:
            doc.extra = {}
        doc.extra.update(extra)
        await kb_service.update_document(doc)

        result_msg = f"已保存到知识库「{kb_name}」"
        if category_path:
            result_msg += f"，分类：{category_path}"
        result_msg += f"\n文档：{title}，{chunks_count} 个知识块"

        logger.info(f"[SaveToKB] 保存成功 | kb_id: {kb_id}, doc_id: {doc.document_id}")
        return result_msg
