"""ask_user tool: Request user input during task execution"""

from src._shared.utils.logger import get_logger

from ...context import PendingUserInput, ToolResult
from ...core.tool import Tool

logger = get_logger(__name__)

ASK_USER_DESCRIPTION = """Ask the user a question and wait for a response. Calling this tool will pause task execution.

Use cases:
- Operations requiring user confirmation before execution (delete, overwrite, send, etc.)
- Missing critical information needed to continue the task
- Need user to choose between multiple options

Do NOT use for:
- Asking "anything else I can help with" after task completion
- Non-blocking suggestions
- Courtesy confirmations"""


class AskUserTool(Tool):
    """System tool: Request user input (blocking)"""

    name = "ask_user"
    description = ASK_USER_DESCRIPTION
    parameters = {
        "type": "object",
        "properties": {
            "question": {
                "type": "string",
                "description": "The question to ask the user"
            }
        },
        "required": ["question"]
    }

    async def execute(
            self,
            question: str = "",
            _tool_call_id: str = "",
            **kwargs
    ) -> ToolResult:
        logger.info(f"[AskUserTool] 请求用户输入 | question: {question[:100]}...")
        return ToolResult(
            output=question,  # 返回问题内容，而不是"等待用户输入..."
            pending_user_input=PendingUserInput(
                tool_call_id=_tool_call_id,
                question=question,
            )
        )
