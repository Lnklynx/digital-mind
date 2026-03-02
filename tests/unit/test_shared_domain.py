"""值对象测试"""
import pytest
from src._shared.domain.messages import ChatMessage, TextContent, ImageContent, ToolCall
from src._shared.domain.messages import ContentType


class TestChatMessage:
    def test_user_message_creation(self):
        msg = ChatMessage.user("Hello world")
        assert msg.content == "Hello world"
        assert msg.role == "user"

    def test_assistant_message_creation(self):
        msg = ChatMessage.assistant("Hi there")
        assert msg.content == "Hi there"
        assert msg.role == "assistant"

    def test_system_message_creation(self):
        msg = ChatMessage.system("You are helpful")
        assert msg.content == "You are helpful"
        assert msg.role == "system"

    def test_tool_message_creation(self):
        msg = ChatMessage.tool("Result", "call-123")
        assert msg.content == "Result"
        assert msg.role == "tool"
        assert msg.tool_call_id == "call-123"

    def test_message_with_tool_calls(self):
        tool_calls = [ToolCall(id="call-1", name="search", arguments={"query": "test"})]
        msg = ChatMessage.assistant("I'll search for that", tool_calls)
        assert len(msg.tool_calls) == 1
        assert msg.tool_calls[0].name == "search"

    def test_has_tool_calls(self):
        tool_calls = [ToolCall(id="call-1", name="search", arguments={})]
        msg = ChatMessage.assistant("Using tool", tool_calls)
        assert msg.has_tool_calls() is True

    def test_has_tool_calls_false(self):
        msg = ChatMessage.user("Hello")
        assert msg.has_tool_calls() is False

    def test_get_text_content_string(self):
        msg = ChatMessage.user("Plain text")
        assert msg.get_text_content() == "Plain text"

    def test_has_images_true(self):
        msg = ChatMessage(
            role="user",
            content=[ImageContent(image_url="http://example.com/image.png")],  # type: ignore
        )
        assert msg.has_images() is True

    def test_has_images_false(self):
        msg = ChatMessage(role="user", content="No images")
        assert msg.has_images() is False

    def test_is_compressible_user_message(self):
        msg = ChatMessage.user("Original content")
        assert msg.is_compressible() is True

    def test_is_compressible_system_message(self):
        msg = ChatMessage.system("System prompt")
        assert msg.is_compressible() is False

    def test_is_compressible_summary(self):
        msg = ChatMessage(role="user", content="Summary", content_type=ContentType.SUMMARY)
        assert msg.is_compressible() is False

    def test_with_content_type(self):
        msg = ChatMessage.user("Original")
        new_msg = msg.with_content_type(ContentType.SUMMARY)
        assert new_msg.content_type == ContentType.SUMMARY
        assert new_msg.content == "Original"

    def test_with_content(self):
        msg = ChatMessage.user("Original")
        new_msg = msg.with_content("New content")
        assert new_msg.content == "New content"
        assert new_msg.role == "user"
