"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 1 - 项目脚手架
功能变化：
1. 新增 FastAPI 应用实例的学习镜像。
2. 新增 GET /health 健康检查接口的详细中文解释。
3. 记录 FastAPI 应用创建、路由注册和调试入口。

学习说明：
这个文件对应运行版的 src/customer_service/main.py。
两份代码的行为必须一致：都创建 app，都提供 /health。
区别是学习镜像会解释每一段代码为什么这样写，帮助理解 FastAPI 项目的入口结构。
"""

from fastapi import FastAPI

# 注意：learning-code 目录只用于学习阅读，不参与生产运行。
# 实际运行请使用 src/customer_service/main.py。
# 为了让本文件能够通过静态编译检查，这里不导入任何学习占位模块。
SERVICE_VERSION = "v0.1.0"
SERVICE_NAME = "customer-service-agent"

# FastAPI(...) 会创建一个 ASGI 应用对象。
# uvicorn 启动时最终需要拿到的就是这个 app 对象。
# title、version、description 会出现在自动生成的 OpenAPI 文档中。
app = FastAPI(
    title="CustomerService Agent",
    version=SERVICE_VERSION,
    description="可插拔的电商独立站智能客服服务。",
)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    """
    返回服务健康状态。

    学习说明：
    @app.get("/health") 是 FastAPI 的路由装饰器。
    当浏览器、宿主站或 Docker 健康检查访问 GET /health 时，FastAPI 会调用这个函数。

    参数：
        无。健康检查不依赖用户输入，避免探活接口因为业务参数失败。

    返回：
        dict[str, str]：包含服务名、版本号和状态。

    调试建议：
        1. 本地启动：uvicorn app.main:app --port 8001
        2. 浏览器访问：http://127.0.0.1:8001/health
        3. 如果无法访问，先检查端口是否被占用，再检查 app.main 是否能导入。
    """
    return {
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "status": "ok",
    }


