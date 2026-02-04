# Web Fetch 工具防护机制设计

## 问题描述

当前 `web_fetch` 工具存在上下文爆炸风险：
- LLM 可能尝试获取超大文件（PDF、大型网页等）
- 默认不截断内容，可能返回数 MB 的文本
- 没有对响应大小的预检和限制
- 缺乏对非文本内容的保护

## 设计目标

实现多层防护机制，在保持 LLM 控制权的同时，提供安全保护避免上下文爆炸。

## 四层防护机制

### 第一层：Content-Length 预检
- **限制**: 5MB（5,242,880 字节）硬编码
- **时机**: 获取响应后立即检查
- **行为**: 超过限制直接拒绝，返回友好错误信息（包含实际大小）

### 第二层：Content-Type 限制
- **允许类型**: 仅 `text/html` 和 `text/plain`
- **拒绝类型**: PDF、图片、视频等所有非文本类型
- **行为**: 返回明确错误信息，说明不支持的内容类型

### 第三层：流式下载保护
- **场景**: 响应没有 Content-Length 头
- **策略**: 边下载边累计大小
- **限制**: 超过 5MB 立即停止
- **优势**: 避免将整个响应加载到内存

### 第四层：硬限制截断
- **限制**: 50KB 字符（50,000 字符）
- **策略**: 软限制（LLM 可控）+ 硬限制（强制保护）
- **行为**: 无论 LLM 如何设置参数，最终返回不超过 50KB
- **提示**: 截断时添加明确的提示信息

## 实现细节

### 常量定义
```python
MAX_DOWNLOAD_SIZE = 5 * 1024 * 1024  # 5MB
HARD_LIMIT_CHARS = 50_000  # 50KB 字符
ALLOWED_CONTENT_TYPES = ["text/html", "text/plain"]
```

### Content-Length 预检
```python
content_length = response.headers.get("content-length")
if content_length and int(content_length) > MAX_DOWNLOAD_SIZE:
    size_mb = int(content_length) / (1024 * 1024)
    return ToolResult(
        output=f"错误: 文件过大 ({size_mb:.2f}MB)，超过 5MB 限制"
    )
```

### Content-Type 限制
```python
content_type = response.headers.get("content-type", "")
if not any(allowed in content_type for allowed in ALLOWED_CONTENT_TYPES):
    return ToolResult(
        output=f"错误: 不支持的内容类型 '{content_type}'，仅支持 HTML 和纯文本"
    )
```

### 流式下载保护
```python
if not content_length:
    chunks = []
    total_size = 0
    async for chunk in response.aiter_bytes():
        total_size += len(chunk)
        if total_size > MAX_DOWNLOAD_SIZE:
            return ToolResult(
                output=f"错误: 下载超过 5MB 限制，已停止"
            )
        chunks.append(chunk)
    raw_content = b"".join(chunks).decode("utf-8", errors="ignore")
else:
    raw_content = response.text
```

### 硬限制截断
```python
# 在最终返回前强制检查
if len(content) > HARD_LIMIT_CHARS:
    content = self._smart_truncate(content, HARD_LIMIT_CHARS)
    content += f"\n\n[安全保护: 内容已强制截断至 50KB]"
```

## 用户体验

### 错误信息示例
- 文件过大: `错误: 文件过大 (15.3MB)，超过 5MB 限制`
- 类型不支持: `错误: 不支持的内容类型 'application/pdf'，仅支持 HTML 和纯文本`
- 流式超限: `错误: 下载超过 5MB 限制，已停止`
- 强制截断: `[安全保护: 内容已强制截断至 50KB]`

## 向后兼容性

- 保持所有现有参数不变
- LLM 仍可通过 `truncate` 和 `max_length` 控制截断
- 硬限制作为安全网，不影响正常使用场景

## 测试场景

1. 正常网页（< 5MB）- 应正常工作
2. 大型网页（> 5MB）- 应被拒绝
3. PDF 文件 - 应被拒绝
4. 无 Content-Length 的大响应 - 应在 5MB 时停止
5. 超长文本（> 50KB）- 应被强制截断
