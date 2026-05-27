# CustomerService Agent

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![LangChain](https://img.shields.io/badge/LangChain-0.2+-orange.svg)](https://python.langchain.com/)

可插拔的电商独立站智能客服服务。基于 Python、FastAPI 和 LangChain 构建，让不同宿主站只需配置即可获得智能客服能力。

[English](README.md) | 简体中文

## 为什么需要 CustomerService

如果把 AI 客服直接写进独立站代码，会面临：

- 模型厂商切换困难
- 客服逻辑和电商业务耦合过深
- 多项目复用成本高
- LLM API key 和用户敏感数据难以隔离
- 不同宿主站的知识库和订单系统难以统一接入

CustomerService 的定位是 **"可插拔客服 AI Gateway"**。宿主站继续控制用户身份、订单权限和业务数据；CustomerService 只接收经过脱敏和授权的最小上下文，然后生成回复。

## 核心能力

| 能力 | 说明 |
|------|------|
| 多模型接入 | OpenAI、Gemini、DeepSeek、GLM、MiniMax 通过统一接口切换 |
| 可插拔 Adapter | 支持 mock、http、solosales 等宿主站适配 |
| 双知识库 | 服务自身知识库 + 宿主站只读知识库 |
| 模板化回复 | 参数化模板减少 token 消耗 |
| 低 Token 规则引擎 | 高频简单问题不走 LLM，降低成本 |
| 安全边界 | 业务数据属于宿主站，Python 服务不持有敏感信息 |

## 快速开始

### 环境要求

- Python 3.11+

### 安装依赖

```bash
pip install -e .
```

### 配置

复制环境变量模板并编辑：

```bash
cp .env.example .env
cp config.yaml.example config.yaml
```

编辑 `.env` 配置你的模型 API key：

```env
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://api.openai.com/v1
```

### 启动服务

```bash
uvicorn app.main:app --port 8001 --reload
```

### 健康检查

```bash
curl http://127.0.0.1:8001/health
```

响应：

```json
{
  "service": "customer-service-agent",
  "version": "0.1.0",
  "status": "ok"
}
```

## 项目结构

```
CustomerService/
├── app/                    # FastAPI 应用入口
├── src/customer_service/   # 生产代码
│   ├── adapters/           # 宿主站适配器
│   ├── api/                # Admin API
│   ├── core/               # 核心配置和错误
│   ├── knowledge/          # 知识库管理
│   ├── llm/                # LLM 工厂
│   ├── security/           # 安全脱敏
│   └── templates/          # 回复模板
├── tests/                  # 测试用例
├── doc/                    # 项目文档
└── learning-code/          # 学习代码（不参与生产）
```

## 测试

```bash
pytest
ruff check src tests
```

## 架构设计

```
商城前台 / 管理后台
        │
        v
宿主站 API 网关（如 SoloSales /api/chat）
        │
        | 鉴权、权限校验、数据脱敏、上下文组装
        v
CustomerService FastAPI 服务
        │
        | 模板引擎 / 规则回复 / 检索 / LangChain
        v
模型供应商：OpenAI、Gemini、DeepSeek、GLM、MiniMax
```

核心设计是**服务化隔离**。宿主站永远是业务数据边界，客服服务是可替换的 AI 网关。

## 安全原则

- Python 服务不直连宿主站数据库
- Python 服务不持有用户 session
- 禁止发送给 LLM：完整邮箱、手机号、地址、支付流水、API key、内部备注
- 订单查询必须由宿主站按登录用户校验后提供脱敏上下文

## 首个适配目标：SoloSales

[SoloSales](https://github.com/Dante-Xr/solo-sales) 是基于 Next.js、Prisma、Better Auth、Upstash Redis 的独立站电商系统。CustomerService 与 SoloSales 的集成采用安全代理模式，详情请参考 [项目介绍](doc/documents/CustomerService-v0.1.0-introduction.md)。

## 许可证

MIT License
