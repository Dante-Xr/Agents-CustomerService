# CustomerService v0.1.0 代码注释规范

## 目标

本项目同时服务两个目的：提供可运行、可测试、可部署的 Python + LangChain 智能客服服务；同时作为学习项目，帮助理解 Python、FastAPI、LangChain、服务化接入和测试验收。

项目采用“双代码交付”规范：`src/` 是运行版代码，`learning-code/` 是学习镜像代码。

## 运行版代码规范

运行版代码目录：`src/customer_service/`。

运行版代码是唯一参与 `pytest`、`ruff check src tests`、`uvicorn src.customer_service.main:app`、Docker build 和生产部署的源码。

运行版代码要求：

- 每个 Python 文件顶部必须写中文文件头。
- 文件头记录开发日期、版本号、关联任务和功能变化。
- 函数内部只保留必要 docstring 和关键设计注释。
- 不写大段教学说明，避免影响生产代码阅读。
- 不记录 API key、token、用户隐私字段或宿主站敏感数据。

## 学习镜像代码规范

学习镜像目录：`learning-code/customer_service/`。

学习镜像的职责：和 `src/customer_service/` 保持同路径、同模块、同函数、同行为；为模块、类、函数补充详细中文解释；解释参数、返回值、异常、设计原因和调试入口；用于学习和阅读，不参与生产构建。

学习镜像禁止作为 Docker 源码、pytest 默认测试目标、宿主站或 API 服务运行入口，也不能为了教学方便改变真实行为。

## 学习文档规范

学习文档目录：`doc/documents/learning-notes/`。

每个阶段至少有一篇学习记录，命名格式如 `phase-01-project-scaffold.md`。学习记录至少包含：本阶段目标、本次完成内容、Python 知识点、FastAPI 或 LangChain 知识点、调试命令、常见错误、排查思路和验收结果。

## 注释边界

运行版代码注释回答“为什么这样设计”。学习镜像代码注释回答“这段代码怎么学、怎么调、哪里容易错”。学习文档回答“这一阶段学到了什么、如何复现、如何排查”。
