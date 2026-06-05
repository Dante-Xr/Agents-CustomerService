# CustomerService v0.2.2 文档整改计划

版本：v0.2.2
日期：2026-06-02
适用范围：[README.md](../../README.md)、[学习记录索引](../documents/learning-notes/README.md)、相关索引与学习路径文档


## 关联文档
- [项目首页 README](../../README.md)
- [学习记录索引](../documents/learning-notes/README.md)
- [学习模板](../documents/learning-notes/learning-note-template.md)
- [术语约定](../documents/learning-notes/naming-and-terms.md)

## 当前状态

README、learning-notes 索引和多篇阶段文档已经完成第一轮收口，当前文档整改的重点不再是大改结构，而是把剩余计划、规格和评审之间的跳转继续统一。

## 下一步

下一步应继续检查 [specs](../specs/customer-service-agent) 和 [plans](.) 里的交叉引用，确保计划、规格、任务、评审与学习记录都使用同一种链接口径。
## 背景

当前项目文档已经形成一定规模，但存在三个明显问题：

1. [README.md](../../README.md) 大面积中文乱码，可读性差，且对“模块存在”和“主流程已接入能力”的表达不够准确。
2. `learning-notes` 阶段文档质量不一致，部分早期文档存在乱码、入口说明过时、时间线断裂和内容混写问题。
3. 学习路径不够连续，缺少把 API、认证、Redis 队列、worker、测试、部署串成一条完整理解路径的文档。

这些问题已经开始影响两个目标：

- 项目作为可学习的 Python/FastAPI/LangChain 工程样例的价值。
- 后续继续开发时文档与代码状态保持同步的难度。

## 整改目标

本次文档整改的目标不是“把所有文档重写一遍”，而是优先恢复文档的可读性、真实性和学习路径连续性。

整改后应达到以下状态：

- [README.md](../../README.md) 可以作为项目首页入口使用。
- `learning-notes` 的时间线和阶段编号清晰。
- 核心学习文档不再乱码。
- 文档明确区分“当前已接入主流程”和“模块存在但尚未接入”。
- 新学习者可以按顺序完成从启动、调试到主流程理解的阅读路径。

## 发现的问题

### README 问题

- 存在大面积中文乱码。
- 管理 API、知识库双源检索、模板系统、多模型能力等描述容易让读者误以为这些都已经进入当前主流程。
- 没有解释 `src.customer_service.main:app` 与 `app.main:app` 的关系。
- 使用了容易过时的静态信息，例如固定测试用例数量。
- 缺少“按学习顺序阅读”的入口说明。

### learning-notes 问题

- 阶段编号断裂：从 `phase-12` 直接跳到 `phase-14`。
- 多篇核心文档仍有严重乱码：
  - `phase-09-chat-api.md`
  - `phase-12-test-acceptance.md`
  - `phase-14-high-concurrency-architecture.md`
  - `phase-15-real-redis-integration.md`
- `phase-14` 混入了多个后续阶段的实施记录，时间线混乱。
- 部分文档仍使用旧入口说明，但没有解释兼容入口与正式入口的区别。
- 缺少“请求生命周期”“Redis 状态机”“测试地图”“从零调试”的串联型文档。
- 前后批次文档模板不统一，后期文档明显更清楚，早期文档颗粒度和结构不足。

## 整改范围

### 本次范围内

- 修复 [README.md](../../README.md) 关键区块乱码和状态表达问题。
- 修复关键 `learning-notes` 文档乱码。
- 修正阶段编号和时间线说明。
- 补一份完整的学习路径入口。
- 新增少量桥接型文档，帮助学习者理解主流程。

### 本次范围外

- 不重写全部历史文档。
- 不在本次文档整改中改动业务代码逻辑。
- 不在本次一次性补完所有部署和云原生说明。
- 不将所有历史阶段拆分到完全一致的格式，但要建立统一模板并逐步迁移。

## 整改原则

1. 先修可读性，再修结构。
2. 先修对学习者有误导的内容，再修风格差异。
3. 文档必须反映当前代码事实，不用理想状态替代现实状态。
4. 对未完成功能必须明确标注“已实现模块”与“未接入主流程”。
5. 文档结构尽量稳定，后续迭代按模板推进。

## 分阶段计划

### 阶段 A：README 恢复可用

目标：让 [README.md](../../README.md) 能作为项目首页阅读入口。

任务：

- 修复首页介绍、项目结构、核心能力、部署、测试区块乱码。
- 增加“当前能力状态”章节。
- 明确：
  - 已接入主流程的能力
  - 已实现但未接入主流程的模块
  - 兼容入口与正式入口的关系
- 删除或替换容易过时的静态统计项，例如固定测试数量。
- 增加“按学习顺序阅读”章节，连接 [learning-notes/README.md](../documents/learning-notes/README.md)、`learning-code/`、`tests/`。

验收标准：

- [README.md](../../README.md) 终端和编辑器中可正常阅读。
- 首屏内容能准确回答“项目现在能做什么”和“项目怎么学”。

### 阶段 B：learning-notes 修复关键乱码与时间线

目标：先把最影响阅读的阶段文档修到可学。

优先文件：

- [phase-09-chat-api.md](../documents/learning-notes/phase-09-chat-api.md)
- [phase-12-test-acceptance.md](../documents/learning-notes/phase-12-test-acceptance.md)
- [phase-14-high-concurrency-architecture.md](../documents/learning-notes/phase-14-high-concurrency-architecture.md)
- [phase-15-real-redis-integration.md](../documents/learning-notes/phase-15-real-redis-integration.md)

任务：

- 修复乱码。
- 清理旧入口说明或补充兼容入口解释。
- 拆开 `phase-14` 中混入的后续阶段实施记录，避免一篇文档承载多条时间线。
- 在 [learning-notes/README.md](../documents/learning-notes/README.md) 中解释 `phase-13` 缺失原因，或补出 `phase-13` 文档。

验收标准：

- 关键阶段文档不再乱码。
- 学习者可以按阶段顺序理解从 API 到高并发架构的演进。

### 阶段 C：补桥接型学习文档

目标：解决“阶段文档都有，但学不起来”的问题。

新增建议文档：

1. `请求生命周期`
   从 `/v1/chat` 进入，到认证、tenant 校验、规则直答、入队、worker 消费、结果查询。

2. `Redis key 与状态机`
   解释 queue、processing、retry、dead letter、result、idempotency 等 key 的职责和排障方法。

3. `测试地图`
   说明每个测试文件覆盖哪个模块、为什么重要、推荐怎么读。

4. `从零调试指南`
   从 `pip install -e .`、`uvicorn`、`/live`、`/ready`、`check_redis.ps1`、`smoke_chat.ps1` 到 `pytest -k` 和 Redis CLI 排障。

5. `LangChain 在本项目中的真实位置`
   解释多模型工厂、Fake LLM、当前主流程与未来目标之间的关系。

验收标准：

- 新学习者可以不跳代码，先通过文档建立整体图景。
- 文档之间有明确跳转关系。

### 阶段 D：统一模板并逐步迁移

目标：让后续阶段文档质量稳定，不再出现前后批次差异明显的问题。

为阶段文档建立统一模板：

- 本阶段目标
- 前置依赖阶段
- 代码入口
- 关键概念
- 调试命令
- 常见错误
- 与上一阶段差异
- 当前未完成边界

先对新增文档和近期常用文档执行该模板，历史文档后续逐步迁移。

## 优先级

### P0

- 修复 [README.md](../../README.md) 关键乱码和错误状态表达。
- 修复 4 篇关键 `learning-notes` 文档乱码。
- 解释或补齐 `phase-13`，修正阶段时间线断层。
- 统一说明正式入口与兼容入口。

### P1

- 增加“请求生命周期”“Redis key 与状态机”“测试地图”三篇桥接文档。
- 给 README 增加“按学习顺序阅读”章节。
- 给近期阶段文档补统一模板字段。

### P2

- 增加“LangChain 在本项目中的真实位置”说明。
- 增加“从零调试指南”。
- 对全部历史文档逐步模板化迁移。

## 建议执行顺序

1. 先修 [README.md](../../README.md)。
2. 再修 4 篇关键乱码 `learning-notes`。
3. 然后补 `phase-13` 或补说明。
4. 再新增桥接型文档。
5. 最后做统一模板整理。

## 验收方式

- 终端读取文档时不再出现大面积乱码。
- README 能准确反映当前代码真实能力。
- [learning-notes/README.md](../documents/learning-notes/README.md) 的阶段路径连续、可解释。
- 新增桥接文档能把学习路径串起来。
- 文档审查后，不再出现“模块存在但误写成主流程已接入”的问题。
