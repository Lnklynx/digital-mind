"""WebSocket 模块 - 实时通信

采用DDD架构设计，提供多用户、多连接、多会话订阅的WebSocket通信能力。

模块结构：
- domain: 核心领域模型（Connection、Event等）
- application: 应用服务层（连接管理、消息路由）
- infrastructure: 基础设施层（WSManager、Redis存储、EventBridge）
- api: FastAPI WebSocket端点
"""
