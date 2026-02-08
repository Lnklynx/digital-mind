"""会话持久化和管理服务"""
from __future__ import annotations

from typing import Sequence

from src._infrastructure.database import async_session
from src.conversation.infrastructure.persistence import ConversationRepo, MessageRepo
from src.conversation.infrastructure.persistence.models import Conversation, Message
from src._shared.domain import ChatMessage, ToolCall
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class ConversationService:
    """
    纯粹的会话持久化和管理服务。
    负责所有与 Conversation 和 Message 模型相关的数据库操作。
    使用 ChatMessage 作为消息的标准格式。

    自治模式：每个操作内部管理会话。
    """

    async def create(self, title: str | None = None) -> Conversation:
        """创建新会话"""
        async with async_session() as db:
            repo = ConversationRepo(db)
            conversation = Conversation(title=title)
            conversation = await repo.create(conversation)
            logger.info(f"[ConversationService] 创建新会话: {conversation.conversation_id}")
            return conversation

    async def get_or_create(self, conversation_id: str) -> Conversation:
        """根据 conversation_id 获取或创建会话"""
        async with async_session() as db:
            repo = ConversationRepo(db)
            conversation = await repo.get_by_id(conversation_id)

            if conversation is None:
                logger.info(f"[ConversationService] 创建新会话: {conversation_id}")
                conversation = Conversation(conversation_id=conversation_id)
                conversation = await repo.create(conversation)

            return conversation

    async def add_message(
            self,
            conversation_id: str,
            role: str,
            content: str,
            extra: dict | None = None,
            raw_content: str | None = None,
            reasoning_content: str | None = None,
            task_id: str | None = None,
    ) -> Message:
        """向会话中添加一条新消息（底层方法）"""
        async with async_session() as db:
            conv_repo = ConversationRepo(db)
            msg_repo = MessageRepo(db)

            conversation = await conv_repo.get_by_id(conversation_id)
            if not conversation:
                raise ValueError(f"会话不存在: {conversation_id}")

            message = Message(
                conversation_id=conversation.conversation_id,
                task_id=task_id,
                role=role,
                content=content,
                raw_content=raw_content,
                reasoning_content=reasoning_content,
                extra=extra,
            )
            return await msg_repo.create(message)

    async def add_chat_message(
            self,
            conversation_id: str,
            message: ChatMessage,
            extra: dict | None = None,
            raw_content: str | None = None,
            reasoning_content: str | None = None,
            task_id: str | None = None,
    ) -> Message:
        """保存 ChatMessage 到数据库"""
        final_extra = extra.copy() if extra else {}

        if message.role == "assistant" and message.tool_calls:
            final_extra["tool_calls"] = [
                {"id": tc.id, "name": tc.name, "args": tc.arguments}
                for tc in message.tool_calls
            ]
        elif message.role == "tool" and message.tool_call_id:
            final_extra["tool_call_id"] = message.tool_call_id

        return await self.add_message(
            conversation_id,
            message.role,
            message.content,
            final_extra if final_extra else None,
            raw_content=raw_content,
            reasoning_content=reasoning_content,
            task_id=task_id,
        )

    async def add_chat_messages_batch(
            self,
            conversation_id: str,
            messages: list[ChatMessage],
    ) -> list[Message]:
        """批量保存 ChatMessage 到数据库，确保按顺序写入"""
        if not messages:
            return []

        async with async_session() as db:
            conv_repo = ConversationRepo(db)
            msg_repo = MessageRepo(db)

            conversation = await conv_repo.get_by_id(conversation_id)
            if not conversation:
                raise ValueError(f"会话不存在: {conversation_id}")

            message_objects = []
            for msg in messages:
                extra = None
                if msg.role == "assistant" and msg.tool_calls:
                    extra = {
                        "tool_calls": [
                            {"id": tc.id, "name": tc.name, "args": tc.arguments}
                            for tc in msg.tool_calls
                        ]
                    }
                elif msg.role == "tool" and msg.tool_call_id:
                    extra = {"tool_call_id": msg.tool_call_id}

                message_obj = Message(
                    conversation_id=conversation.conversation_id,
                    role=msg.role,
                    content=msg.content,
                    extra=extra,
                )
                message_objects.append(message_obj)

            result = await msg_repo.create_batch(message_objects)
            logger.info(f"批量保存消息 | conversation_id: {conversation_id}, count: {len(result)}")
            return result

    async def load_history(
            self,
            conversation_id: str,
            for_agent: bool = False,
    ) -> list[ChatMessage]:
        """从数据库加载历史消息为 ChatMessage 列表
        
        Args:
            conversation_id: 会话UID
            for_agent: 是否用于 Agent 上下文构建
                - False: 加载所有消息（用于 API 展示）
                - True: 只加载未压缩的消息（用于 Agent，避免重复压缩）
        """
        async with async_session() as db:
            conv_repo = ConversationRepo(db)
            msg_repo = MessageRepo(db)

            conversation = await conv_repo.get_by_id(conversation_id)
            if not conversation:
                return []

            # for_agent=True 时只加载未压缩的消息，避免重复处理已压缩内容
            rows: Sequence[Message] = await msg_repo.list_by_conversation(
                conversation.conversation_id,
                include_compressed=not for_agent,
            )

            history: list[ChatMessage] = []
            pending_tool_call_ids: set[str] = set()
            pending_assistant_idx: int | None = None

            for row in rows:
                if row.role == "user":
                    # 遇到 user 消息时，检查是否有未完成的 tool_calls
                    if pending_tool_call_ids and pending_assistant_idx is not None:
                        logger.warning(
                            f"移除未完成的 tool_calls | conversation_id: {conversation.id}, "
                            f"tool_call_ids: {pending_tool_call_ids}"
                        )
                        # 将之前的 assistant 消息改为无 tool_calls
                        old_msg = history[pending_assistant_idx]
                        history[pending_assistant_idx] = ChatMessage.assistant(old_msg.content, None, db_id=old_msg.db_id)
                    pending_tool_call_ids.clear()
                    pending_assistant_idx = None
                    msg = ChatMessage.user(row.content, db_id=row.id)
                    history.append(msg)

                elif row.role == "assistant":
                    # 遇到新 assistant 消息时，检查前一个是否有未完成的 tool_calls
                    if pending_tool_call_ids and pending_assistant_idx is not None:
                        logger.warning(
                            f"移除未完成的 tool_calls | conversation_id: {conversation.id}, "
                            f"tool_call_ids: {pending_tool_call_ids}"
                        )
                        old_msg = history[pending_assistant_idx]
                        history[pending_assistant_idx] = ChatMessage.assistant(old_msg.content, None, db_id=old_msg.db_id)

                    pending_tool_call_ids.clear()
                    pending_assistant_idx = None

                    tool_calls = []
                    if row.extra and "tool_calls" in row.extra:
                        for tc in row.extra["tool_calls"]:
                            tool_calls.append(
                                ToolCall(
                                    id=tc.get("id", ""),
                                    name=tc.get("name", ""),
                                    arguments=tc.get("args", {}),
                                )
                            )
                            pending_tool_call_ids.add(tc.get("id", ""))
                        pending_assistant_idx = len(history)

                    msg = ChatMessage.assistant(row.content, tool_calls if tool_calls else None, db_id=row.id)
                    history.append(msg)

                elif row.role == "tool":
                    if not pending_tool_call_ids:
                        logger.warning(
                            f"跳过孤立的 ToolMessage | "
                            f"conversation_id: {conversation.id}, message_id: {row.id}"
                        )
                        continue
                    tool_call_id = row.extra.get("tool_call_id", "") if row.extra else ""
                    pending_tool_call_ids.discard(tool_call_id)
                    if not pending_tool_call_ids:
                        pending_assistant_idx = None
                    msg = ChatMessage.tool(row.content, tool_call_id, db_id=row.id)
                    history.append(msg)

                elif row.role == "system":
                    msg = ChatMessage.system(row.content, db_id=row.id)
                    history.append(msg)

            # 最终检查：如果还有未完成的 tool_calls
            if pending_tool_call_ids and pending_assistant_idx is not None:
                logger.warning(
                    f"移除未完成的 tool_calls | conversation_id: {conversation.id}, "
                    f"tool_call_ids: {pending_tool_call_ids}"
                )
                old_msg = history[pending_assistant_idx]
                history[pending_assistant_idx] = ChatMessage.assistant(old_msg.content, None, db_id=old_msg.db_id)

            return history

    async def load_messages_since(
            self,
            conversation_id: str,
            since: datetime,
    ) -> list[ChatMessage]:
        """加载指定时间之后的消息

        用于任务级别的记忆提取，只获取当前任务相关的消息。

        Args:
            conversation_id: 会话UID
            since: 起始时间（不包含）
        """
        async with async_session() as db:
            msg_repo = MessageRepo(db)
            rows = await msg_repo.list_since(conversation_id, since)

            return [
                ChatMessage(role=row.role, content=row.content, db_id=row.id)
                for row in rows
                if row.role in ("user", "assistant") and row.content
            ]

    async def load_messages_by_task(self, task_id: str) -> list[ChatMessage]:
        """加载指定任务的所有消息

        Args:
            task_id: 任务ID
        """
        async with async_session() as db:
            msg_repo = MessageRepo(db)
            rows = await msg_repo.list_by_task(task_id)

            return [
                ChatMessage(role=row.role, content=row.content, db_id=row.id)
                for row in rows
                if row.role in ("user", "assistant") and row.content
            ]

    async def load_history_for_api(self, conversation_id: str) -> list[dict]:
        """提供给 API 的历史消息数据结构"""
        async with async_session() as db:
            conv_repo = ConversationRepo(db)
            msg_repo = MessageRepo(db)

            conversation = await conv_repo.get_by_id(conversation_id)
            if conversation is None:
                return []

            rows: Sequence[Message] = await msg_repo.list_by_conversation(conversation.conversation_id)
            return [{"role": row.role, "content": row.content} for row in rows]

    async def get_by_id(self, conversation_id: str) -> Conversation | None:
        """根据 conversation_id 获取会话（不创建）"""
        async with async_session() as db:
            repo = ConversationRepo(db)
            return await repo.get_by_id(conversation_id)

    async def list_conversations(self) -> Sequence[Conversation]:
        """获取所有未删除的会话列表，按创建时间倒序"""
        async with async_session() as db:
            repo = ConversationRepo(db)
            return await repo.list_all()

    async def delete_conversation(self, conversation_id: str) -> bool:
        """软删除会话，返回是否成功删除"""
        async with async_session() as db:
            repo = ConversationRepo(db)
            conversation = await repo.get_by_id(conversation_id)
            if conversation is None:
                return False
            await repo.soft_delete(conversation)
            logger.info(f"[ConversationService] 删除会话: {conversation_id}")
            return True

    async def bind_resources(self, conversation_id: str, resource_ids: list[str]) -> None:
        """绑定资源到会话（追加，不覆盖）"""
        if not resource_ids:
            return
        async with async_session() as db:
            repo = ConversationRepo(db)
            conversation = await repo.get_by_id(conversation_id)
            if not conversation:
                return

            existing = set(conversation.extra.get("resource_ids", []))
            existing.update(resource_ids)
            conversation.extra = {**conversation.extra, "resource_ids": list(existing)}
            await db.commit()

    async def get_bound_resource_ids(self, conversation_id: str) -> list[str]:
        """获取会话绑定的资源ID列表"""
        async with async_session() as db:
            repo = ConversationRepo(db)
            conversation = await repo.get_by_id(conversation_id)
            if not conversation:
                return []
            return conversation.extra.get("resource_ids", [])

    async def persist_compression(
            self,
            conversation_id: str,
            summary_content: str,
            compressed_message_ids: list[int],
    ) -> Message | None:
        """持久化压缩结果
        
        压缩流程：
        1. 将被压缩的消息标记为 compressed=True
        2. 创建一条新的摘要消息（type="summary"）
        
        下次加载时（for_agent=True）：
        - 跳过 compressed=True 的消息
        - 加载摘要消息和未压缩的最近消息
        
        Args:
            conversation_id: 会话UID
            summary_content: 压缩生成的摘要内容
            compressed_message_ids: 被压缩的原始消息ID列表
            
        Returns:
            创建的摘要消息，如果失败返回 None
        """
        if not compressed_message_ids:
            return None

        async with async_session() as db:
            conv_repo = ConversationRepo(db)
            msg_repo = MessageRepo(db)

            conversation = await conv_repo.get_by_id(conversation_id)
            if not conversation:
                logger.warning(f"持久化压缩失败：会话不存在 | conversation_id: {conversation_id}")
                return None

            # 1. 标记原消息为已压缩
            await msg_repo.mark_compressed(compressed_message_ids)
            logger.info(
                f"标记消息为已压缩 | conversation_id: {conversation_id}, "
                f"count: {len(compressed_message_ids)}"
            )

            # 2. 创建摘要消息
            summary_msg = Message(
                conversation_id=conversation.conversation_id,
                role="system",
                content=summary_content,
                extra={"type": "summary", "compressed_ids": compressed_message_ids},
            )
            summary_msg = await msg_repo.create(summary_msg)
            logger.info(
                f"创建摘要消息 | conversation_id: {conversation_id}, "
                f"message_id: {summary_msg.id}"
            )

            return summary_msg


# 全局实例
convo_service = ConversationService()
