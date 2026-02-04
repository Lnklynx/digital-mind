# 数据库迁移

本目录包含数据库迁移脚本。

## 迁移文件

### 001_add_workspace_sync_fields.sql

**日期**: 2026-02-04
**描述**: 沙箱工作区同步优化 - 添加持久化字段

**变更内容**:
- 添加 `workspace_restored` 字段：工作区是否已从 MinIO 恢复
- 添加 `last_sync_at` 字段：最后同步时间
- 添加 `sync_version` 字段：同步版本号（用于增量同步）

**应用方法**:

```bash
# 使用 psql 应用迁移
psql -U <username> -d <database> -f migrations/001_add_workspace_sync_fields.sql

# 或使用环境变量
psql $DATABASE_URL -f migrations/001_add_workspace_sync_fields.sql
```

**回滚方法**:

```sql
-- 如果需要回滚，执行以下 SQL
ALTER TABLE apex_sandbox_instance
DROP COLUMN IF EXISTS workspace_restored,
DROP COLUMN IF EXISTS last_sync_at,
DROP COLUMN IF EXISTS sync_version;
```

## 开发环境

在开发环境中，SQLModel 会自动创建缺失的字段，无需手动应用迁移。

## 生产环境

在生产环境中，建议在部署前手动应用迁移脚本，确保数据库结构与代码一致。
