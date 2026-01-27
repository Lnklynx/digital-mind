#!/usr/bin/env python3
"""配置阿里云 OSS Bucket 的 CORS 规则

此脚本用于配置 OSS bucket 的 CORS 规则，允许浏览器直接上传文件。

使用方法：
    python scripts/setup_oss_cors.py
"""

import sys
from pathlib import Path

# 添加项目根目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent))

import oss2
from src._infrastructure.config import get_settings


def setup_cors():
    """配置 OSS bucket 的 CORS 规则"""
    settings = get_settings()

    if not settings.oss_access_key_id or not settings.oss_bucket:
        print("❌ 错误：未配置 OSS 相关环境变量")
        print("请确保设置了以下环境变量：")
        print("  - OSS_ACCESS_KEY_ID")
        print("  - OSS_ACCESS_KEY_SECRET")
        print("  - OSS_BUCKET")
        print("  - OSS_ENDPOINT")
        return False

    # 创建 OSS 客户端
    auth = oss2.Auth(settings.oss_access_key_id, settings.oss_access_key_secret)
    bucket = oss2.Bucket(auth, settings.oss_endpoint, settings.oss_bucket)

    print(f"正在配置 OSS bucket: {settings.oss_bucket}")
    print(f"Endpoint: {settings.oss_endpoint}")

    # 定义 CORS 规则
    cors_rules = [
        oss2.models.CorsRule(
            allowed_origins=["*"],  # 允许所有来源（生产环境建议限制为具体域名）
            allowed_methods=["GET", "POST", "PUT", "DELETE", "HEAD"],
            allowed_headers=["*"],
            expose_headers=["ETag", "x-oss-request-id"],
            max_age_seconds=3600
        )
    ]

    try:
        # 设置 CORS 规则
        bucket.put_bucket_cors(oss2.models.BucketCors(cors_rules))
        print("✅ CORS 规则配置成功！")

        # 验证配置
        cors = bucket.get_bucket_cors()
        print("\n当前 CORS 规则：")
        for i, rule in enumerate(cors.rules, 1):
            print(f"\n规则 {i}:")
            print(f"  允许的来源: {rule.allowed_origins}")
            print(f"  允许的方法: {rule.allowed_methods}")
            print(f"  允许的头部: {rule.allowed_headers}")
            print(f"  暴露的头部: {rule.expose_headers}")
            print(f"  最大缓存时间: {rule.max_age_seconds}秒")

        return True
    except Exception as e:
        print(f"❌ 配置失败: {e}")
        return False


if __name__ == "__main__":
    success = setup_cors()
    sys.exit(0 if success else 1)
