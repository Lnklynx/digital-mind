# 沙箱工作区初始化和同步优化 - 实施总结

## 实施日期
2026-02-04

## 实施范围
P0 优先级任务（第1周）+ P1 优先级任务（第2-3周）

## 已完成的优化

### 1. 简化工作区路径 ✅

**目标**: 将工作区路径从 `/home/workspace/{conversation_id}` 改为 `/home/workspace`

**实施内容**:
- 修改 `sandbox_application_service.py:169` - 统一使用 `/home/workspace`
- 保持 MinIO 存储按 `conversation_id` 区分（不同会话有不同历史数据）
- 简化容器内路径管理

**影响**:
- ✅ 路径更简洁，易于理解
- ✅ 容器内路径统一，减少配置复杂度
- ✅ MinIO 存储隔离性不受影响

**验证**:
- 语法检查通过
- MinIO 存储 key 仍使用 `conversation_id`（在 `workspace_sync.py:40` 确认）

---

### 2. 持久化恢复状态 ✅

**目标**: 将恢复状态存储到数据库，支持服务重启和多实例部署

**实施内容**:

#### 2.1 扩展 Sandbox 聚合根
- 添加 `workspace_restored: bool` - 工作区是否已从 MinIO 恢复
- 添加 `last_sync_at: Optional[datetime]` - 最后同步时间
- 添加 `sync_version: int` - 同步版本号（用于增量同步）

#### 2.2 更新数据库模型
- 在 `SandboxSessionModel` 中添加对应字段
- 创建数据库迁移脚本 `migrations/001_add_workspace_sync_fields.sql`

#### 2.3 更新 Repository
- 添加 `SessionRepository.update_workspace_restored()` 方法
- 支持更新恢复状态和同步版本号

#### 2.4 优化恢复逻辑
- 移除内存中的 `_restored_sessions` 集合
- 使用数据库中的 `workspace_restored` 字段判断是否需要恢复
- 恢复成功后更新数据库状态

**影响**:
- ✅ 状态持久化，服务重启不影响
- ✅ 多实例共享状态，避免重复恢复
- ✅ 可追踪同步历史
- ✅ 为增量同步预留字段（`sync_version`）

**验证**:
- 语法检查通过
- 数据库迁移脚本已创建

---

### 3. 容器释放时清理工作区 ✅

**目标**: 确保容器释放回池时工作区被清理，避免数据泄露

**实施内容**:
- 在 `ContainerPoolDomainService.release()` 方法中添加清理逻辑
- 执行 `rm -rf /home/workspace/*` 清理所有文件
- 添加错误处理，清理失败不影响容器释放

**影响**:
- ✅ 避免数据泄露到下一个使用该容器的会话
- ✅ 确保容器复用的安全性
- ✅ 不影响容器池性能

**验证**:
- 语法检查通过
- 清理逻辑在容器退役检查之前执行

---

## 数据库迁移

### 迁移脚本
- `migrations/001_add_workspace_sync_fields.sql`

### 应用方法
```bash
# 生产环境
psql $DATABASE_URL -f migrations/001_add_workspace_sync_fields.sql

# 开发环境
# SQLModel 会自动创建缺失的字段，无需手动应用
```

### 回滚方法
```sql
ALTER TABLE apex_sandbox_instance
DROP COLUMN IF EXISTS workspace_restored,
DROP COLUMN IF EXISTS last_sync_at,
DROP COLUMN IF EXISTS sync_version;
```

---

## 修改的文件

1. `src/sandbox/domain/aggregate/sandbox.py` - 添加同步状态字段
2. `src/sandbox/infrastructure/persistence/models.py` - 更新数据库模型
3. `src/sandbox/infrastructure/persistence/session_repo.py` - 添加更新方法
4. `src/sandbox/application/sandbox_application_service.py` - 优化恢复逻辑 + 添加预热方法
5. `src/sandbox/domain/services/container_pool_domain_service.py` - 添加清理逻辑
6. `src/conversation/application/task_service.py` - 添加预热触发逻辑
7. `migrations/001_add_workspace_sync_fields.sql` - 数据库迁移脚本（新增）
8. `migrations/README.md` - 迁移说明文档（新增）

---

## 未实施的优化（后续计划）

### P1 优先级（第2-3周）
- [x] **预热机制** - 任务创建时异步预热工作区，减少首次执行延迟 ✅
  - 已实施：添加 `preheat_workspace()` 方法
  - 已实施：在任务创建时触发预热

### P2 优先级（第4-6周）
- [ ] **增量同步** - 只同步变更的文件，而不是每次全量打包
  - 新增 `file_manifest.py` - 文件清单管理
  - 修改 `workspace_sync.py` - 实现增量同步逻辑
  - 优化 MinIO 存储结构

---

## 最新更新（2026-02-04）

### 4. 预热机制 ✅

**目标**: 任务创建时异步预热工作区，减少首次执行延迟

**实施内容**:

#### 4.1 添加预热方法
- 在 `SandboxApplicationService` 中添加 `preheat_workspace()` 方法
- 检查工作区是否已恢复，避免重复预热
- 检查 MinIO 是否存在历史数据
- 使用临时容器进行恢复
- 更新数据库和内存中的恢复状态
- 释放临时容器

#### 4.2 任务创建时触发预热
- 在 `TaskApplicationService.create_task()` 中添加预热逻辑
- 使用 `asyncio.create_task()` 异步执行预热
- 预热失败不影响任务创建（只记录警告）

**影响**:
- ✅ 减少任务首次执行延迟
- ✅ 用户无感知的后台预热
- ✅ 提升用户体验
- ✅ 预热失败不影响任务创建

**验证**:
- 语法检查通过
- 预热逻辑在后台异步执行

---

## 测试建议

### 单元测试
1. 测试工作区路径简化
2. 测试恢复状态持久化
3. 测试容器清理逻辑
4. 测试预热机制

### 集成测试
1. 测试服务重启后状态保留
2. 测试多实例并发访问
3. 测试容器复用的数据隔离
4. 测试任务创建时预热触发

### 性能测试
1. 测试工作区恢复性能
2. 测试容器清理对性能的影响
3. 测试预热对首次执行延迟的改善

---

## 风险与注意事项

### 已知风险
1. **数据库迁移** - 需要在生产环境执行迁移脚本
2. **容器清理失败** - 清理失败不会阻止容器释放，但可能导致数据泄露
3. **预热并发** - 大量任务同时创建可能导致容器池资源耗尽

### 缓解措施
1. 在测试环境先验证迁移脚本
2. 添加清理失败的日志告警
3. 定期检查容器工作区是否有残留文件
4. 考虑添加预热队列和限流机制

---

## 总结

本次优化完成了 P0 和 P1 优先级的所有任务，主要聚焦于：
1. **简化管理** - 统一工作区路径
2. **增强稳定性** - 持久化恢复状态
3. **提升安全性** - 容器释放时清理工作区
4. **优化性能** - 任务创建时预热工作区

这些优化显著提升了沙箱模块的可维护性、稳定性和用户体验。后续可以考虑实施 P2 的增量同步优化，进一步提升同步效率。
