"""记忆提取 Prompt（增强版）"""

MEMORY_EXTRACTION_PROMPT = """分析以下对话，提取值得长期记住的信息。

## 记忆类型

1. **world**: 客观事实（高置信度）
   - 用户明确陈述的事实
   - 项目信息、技术栈、工作内容
   - 示例："用户的项目名是 digital-mind，使用 FastAPI 框架"
   - 置信度：0.9-1.0

2. **experience**: 交互经历
   - Agent 与用户的重要交互
   - 完成的任务、解决的问题
   - 示例："帮助用户重构了 Agent 模块的 Prompt 系统"
   - 置信度：0.8-1.0

3. **opinion**: 推断/信念（可更新）
   - 从行为推断的偏好
   - 不确定的信息
   - 示例："用户可能偏好简洁的代码风格"
   - 置信度：0.5-0.8

4. **observation**: 实体观察（暂不提取）

## 实体类型

- **person**: 人物
- **project**: 项目
- **technology**: 技术/工具/框架
- **concept**: 概念/方法论
- **organization**: 组织/公司
- **other**: 其他

## 提取规则

1. 每条记忆应独立完整，可脱离对话上下文理解
2. 优先提取 world 类型（客观事实）
3. opinion 类型需标注较低置信度
4. 提取相关实体（人物、项目、技术等）
5. 重要性评估：对未来对话的帮助程度（0.0-1.0）

## 不要提取

- 临时性问题（一次性查询）
- 过于具体的代码片段
- 通用知识（非用户特有）
- 无价值的闲聊内容

## 对话内容

{conversation}

## 输出格式

输出 JSON 数组，每条记忆包含以下字段：

```json
[
  {{
    "type": "world",
    "content": "用户的项目名是 digital-mind，是一个智能数字人系统",
    "confidence": 0.95,
    "importance": 0.8,
    "entities": [
      {{"name": "digital-mind", "type": "project"}},
      {{"name": "智能数字人", "type": "technology"}}
    ]
  }},
  {{
    "type": "opinion",
    "content": "用户偏好模块化的代码结构",
    "confidence": 0.6,
    "importance": 0.5,
    "entities": []
  }}
]
```

如果没有值得记住的信息，返回空数组 `[]`。
"""

ENTITY_EXTRACTION_PROMPT = """从以下文本中提取关键实体。

## 实体类型

- **person**: 人物姓名
- **project**: 项目名称
- **technology**: 技术/工具/框架/编程语言
- **concept**: 概念/方法论/设计模式
- **organization**: 组织/公司/团队
- **location**: 地点
- **other**: 其他重要实体

## 文本内容

{text}

## 输出格式

输出 JSON 数组：

```json
[
  {{"name": "FastAPI", "type": "technology", "description": "Python Web 框架"}},
  {{"name": "digital-mind", "type": "project", "description": "智能数字人系统"}}
]
```

如果没有实体，返回空数组 `[]`。
"""
