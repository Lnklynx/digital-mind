"""Usage 模块 - 可观测性基础设施

职责：LLM Token 使用统计和分析

定位：可观测性基础设施，类似于日志、指标、追踪。
被 agent_core、context、tools 等模块调用，记录 Token 消耗。

架构：
- domain/: 领域层（LLMUsageEntity、UsageRepository 接口）
- application/: 应用层（UsageService）
- infrastructure/: 基础设施层（UsageRepositoryImpl）
- api/: API 层（用量统计查询接口）

使用场景：
- agent_core: Agent 主循环中记录 Token 消耗
- context: 摘要/压缩场景记录 Token 消耗
- tools: 知识库保存等工具中记录 Token 消耗
"""

# Domain exports
from .domain import (
    LLMUsageEntity,
    UsageRepository,
)

# Application exports
from .application import (
    UsageService,
)

# Infrastructure exports
from .infrastructure import (
    UsageRepositoryImpl,
)

__all__ = [
    # Domain
    "LLMUsageEntity",
    "UsageRepository",
    # Application
    "UsageService",
    # Infrastructure
    "UsageRepositoryImpl",
]
