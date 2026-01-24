"""反思系统 Prompt"""

CONFLICT_DETECTION_PROMPT = """分析新记忆与现有记忆是否存在冲突。

## 冲突类型

1. **contradiction**: 矛盾 - 新旧记忆内容相互矛盾
2. **update**: 更新 - 新记忆是旧记忆的更新版本
3. **duplicate**: 重复 - 新旧记忆表达相同信息

## 新记忆

{new_memory}

## 现有记忆列表

{existing_memories}

## 输出格式

输出 JSON 数组，每个冲突包含：

```json
[
  {{
    "existing_index": 0,
    "conflict_type": "update",
    "similarity": 0.85,
    "suggestion": "supersede"
  }}
]
```

suggestion 可选值：
- "supersede": 新记忆取代旧记忆
- "merge": 合并两条记忆
- "keep_both": 保留两条
- "discard_new": 丢弃新记忆

如果没有冲突，返回空数组 `[]`。
"""

MEMORY_MERGE_PROMPT = """合并以下两条相关记忆为一条更完整的记忆。

## 记忆 1

{memory1}

## 记忆 2

{memory2}

## 要求

1. 保留两条记忆的关键信息
2. 去除重复内容
3. 保持简洁清晰
4. 选择更高的置信度

## 输出格式

```json
{{
  "content": "合并后的记忆内容",
  "confidence": 0.9,
  "importance": 0.7
}}
```
"""
