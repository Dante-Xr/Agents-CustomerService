"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 1 - 项目脚手架
功能变化：
1. 新增 uvicorn app.main:app 兼容入口。
2. 从 src.customer_service.main 导入 FastAPI 应用实例。
3. 避免在入口层写业务逻辑，便于后续打包和学习镜像同步。
"""

from src.customer_service.main import app

__all__ = ["app"]
