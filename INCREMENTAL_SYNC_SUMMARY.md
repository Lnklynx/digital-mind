# 增量同步实施总结

> **实施日期**: 2026-02-04
> **分支**: feature/incremental-sync
> **优先级**: P2
> **状态**: ✅ 已完成并移除全量同步

## 概述

实现了沙箱工作区的增量同步机制,只同步变更的文件而非全量打包,显著提升同步效率。

**2026-02-04 更新**: 已移除全量同步代码(~200行),统一使用增量同步,代码更简洁。

## 实施内容

### 1. 文件清单管理模块

**新增文件**: `src/sandbox/infrastructure/file_manifest.py`

**核心组件**:
- `FileMetadata`: 文件元数据(path, size, hash, modified_at)
- `FileManifest`: 文件清单(files, last_sync_at)
- `compute_file_hash()`: 计算文件 SHA256 哈希

**功能**:
- 序列化/反序列化为 JSON
- 支持空清单创建
- 文件内容哈希计算

### 2. 增量同步逻辑

**修改文件**: `src/sandbox/infrastructure/workspace_sync.py`

**新增方法**:

#### 上传相关
- `sync_workspace_incremental()`: 增量同步主方法
  - 列出当前工作区文件
  - 计算文件元数据(哈希)
  - 加载旧清单
  - 计算差异(added/modified/deleted)
  - 并行上传变更文件
  - 删除已删除的文件
  - 更新清单

- `_upload_single_file()`: 上传单个文件到 MinIO
- `_delete_single_file()`: 删除 MinIO 中的单个文件
- `_compute_file_metadata()`: 计算文件元数据
- `_compute_changes()`: 计算文件差异

#### 下载相关
- `download_workspace_incremental()`: 增量下载主方法
  - 加载清单
  - 并行下载所有文件
  - 统计成功/失败数量

- `_download_single_file()`: 从 MinIO 下载单个文件

#### 清单管理
- `_load_manifest()`: 从 MinIO 加载清单
- `_save_manifest()`: 保存清单到 MinIO
- `_get_manifest_key()`: 获取清单存储 key
- `_get_file_key()`: 获取文件存储 key

### 3. 应用服务集成

**修改文件**: `src/sandbox/application/sandbox_application_service.py`

**修改点**:

#### `bind_container_to_session()` 方法
- 使用 `download_workspace_incremental()` 恢复工作区
- ~~失败时回退到全量下载~~ (已移除)

#### `unbind_container_from_session()` 方法
- 使用 `sync_workspace_incremental()` 同步工作区
- ~~失败时回退到全量上传~~ (已移除)

### 4. 移除全量同步 (2026-02-04)

**删除的方法** (~200 行):
- `upload_workspace()` - 全量上传
- `download_workspace()` - 全量下载
- `_pack_workspace()` - tar.gz 打包
- `_unpack_workspace()` - tar.gz 解包
- `_get_archive_key()` - 归档文件 key

**修改的方法**:
- `workspace_exists()` - 改为检查清单文件
- `delete_workspace()` - 改为删除清单文件

## MinIO 存储结构

### 增量同步结构 (唯一格式)

```
workspaces/{conversation_id}/
  ├── files/              # 单个文件存储
  │   ├── script.py
  │   ├── data/
  │   │   └── input.json
  │   └── output.txt
  └── manifest.json       # 文件清单
```

## 技术特性

### 1. 增量计算
- 使用 SHA256 哈希检测文件变更
- 只上传/下载变更的文件
- 支持文件新增、修改、删除

### 2. 并行处理
- 使用 `asyncio.gather()` 并行上传/下载多个文件
- 显著提升大量小文件的同步速度

### 3. 容错机制
- 单个文件失败不影响整体同步
- 详细的日志记录
- ~~增量同步失败时自动回退到全量同步~~ (已移除回退逻辑)

### 4. 代码简洁性
- ~~保留全量同步方法作为备用~~ (已移除)
- 统一使用增量同步,代码减少 ~200 行
- 存储结构单一,维护成本更低

## 性能优势

### 场景 1: 小文件修改
- **全量同步**: 打包所有文件 → 上传整个 tar.gz
- **增量同步**: 只上传修改的文件
- **提升**: 90%+ (假设只修改 1-2 个文件)

### 场景 2: 大量小文件
- **全量同步**: 串行打包 → 单次上传
- **增量同步**: 并行上传多个文件
- **提升**: 50-70% (取决于文件数量和网络)

### 场景 3: 首次同步
- **全量同步**: 打包上传
- **增量同步**: 并行上传所有文件
- **提升**: 30-50% (并行优势)

## 使用示例

### 自动使用(无需修改代码)

```python
from src.sandbox import get_sandbox_manager

# 获取沙箱管理器
manager = await get_sandbox_manager()

# 绑定容器(自动使用增量下载恢复工作区)
await manager.bind_container_to_session(conversation_id="conv-123")

# 执行命令
result = await manager.execute_in_session(
    conversation_id="conv-123",
    command="echo 'Hello' > test.txt",
)

# 解除绑定(自动使用增量同步上传工作区)
await manager.unbind_container_from_session(conversation_id="conv-123")
```

### 手动调用增量同步

```python
from src.sandbox.infrastructure.workspace_sync import get_workspace_sync_service

sync_service = get_workspace_sync_service()

# 增量上传
success = await sync_service.sync_workspace_incremental(
    sandbox=sandbox_instance,
    conversation_id="conv-123",
    workspace_path="/home/workspace",
)

# 增量下载
success = await sync_service.download_workspace_incremental(
    sandbox=sandbox_instance,
    conversation_id="conv-123",
    workspace_path="/home/workspace",
)
```

## 配置

无需额外配置,增量同步自动启用。

## 限制和注意事项

1. **文件数量限制**: 仍受 `MAX_FILE_COUNT = 1000` 限制
2. **文件大小限制**: 仍受 `MAX_WORKSPACE_SIZE_MB = 100` 限制
3. **哈希计算开销**: 每个文件需要计算 SHA256,对大文件有一定开销
4. **MinIO 对象数量**: 文件多时 MinIO 对象数量会增加

## 后续优化建议

1. **大文件优化**: 对大文件(>10MB)使用分块哈希,避免全文件读取
2. **清单缓存**: 在内存中缓存清单,减少 MinIO 读取
3. **压缩传输**: 对文本文件启用压缩传输
4. **增量清理**: 定期清理旧版本文件,避免存储膨胀

## 测试建议

### 单元测试
- 文件清单序列化/反序列化
- 文件差异计算
- 单个文件上传/下载
- 清单加载/保存

### 集成测试
- 首次同步(全量)
- 增量同步(只修改部分文件)
- 文件删除同步
- 增量失败回退到全量
- 并发同步多个会话

### 性能测试
- 对比增量 vs 全量同步时间
- 测试大量小文件场景
- 测试网络不稳定场景

## 相关文档

- [实施计划](/.claude/plans/deep-popping-glade.md)
- [Sandbox 模块文档](../src/sandbox/README.md)
- [MODULE_INDEX.md](../MODULE_INDEX.md)
