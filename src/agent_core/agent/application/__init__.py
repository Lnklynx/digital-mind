"""Agent Core Application 层

包含 Agent 实体和构建函数。
"""

from .agent import Agent
from .factory import build, build_from_id

__all__ = ["Agent", "build", "build_from_id"]
