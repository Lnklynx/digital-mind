-- 沙箱工作区同步优化 - 添加持久化字段
-- 日期: 2026-02-04
-- 描述: 添加工作区恢复状态字段，支持服务重启和多实例部署

-- 添加新字段到 apex_sandbox_instance 表
ALTER TABLE apex_sandbox_instance
ADD COLUMN IF NOT EXISTS workspace_restored BOOLEAN DEFAULT FALSE,
ADD COLUMN IF NOT EXISTS last_sync_at TIMESTAMP NULL,
ADD COLUMN IF NOT EXISTS sync_version INTEGER DEFAULT 0;

-- 更新现有记录（假设都未恢复）
UPDATE apex_sandbox_instance
SET workspace_restored = FALSE
WHERE workspace_restored IS NULL;

-- 添加注释
COMMENT ON COLUMN apex_sandbox_instance.workspace_restored IS '工作区是否已从 MinIO 恢复';
COMMENT ON COLUMN apex_sandbox_instance.last_sync_at IS '最后同步时间';
COMMENT ON COLUMN apex_sandbox_instance.sync_version IS '同步版本号（用于增量同步）';
