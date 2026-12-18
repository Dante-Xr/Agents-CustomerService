# CustomerService 文档中心

本目录采用版本优先、证据驱动的文档结构。当前代码事实只写入本目录；旧 `doc/` 保持为不可修改的迁移来源。

## 当前状态

| 项目 | 值 | 证据 |
| --- | --- | --- |
| 包版本 | `0.1.0` | `pyproject.toml` |
| 运行时服务版本 | `v0.2.2` | `src/customer_service/__init__.py` |
| 已实现功能阶段 | v0.2.4（未打 tag） | v0.2.4 代码与测试 |
| HEAD | `8ad7b4d022071a4d787452f13ebda367a5ce91c0` | Git |
| 最新 Git tag | 无 | Git |

这些标识尚未对齐；本次迁移只记录差异，不修改包或运行时版本。

## 入口

- [当前规格](specs/current.md)：唯一的已生效行为规格。
- [架构概览](architecture/overview.md) 与 [运行链路](architecture/runtime.md)：系统职责和运行方式。
- [版本路线图](releases/roadmap.md) 与 [发布清单](releases/manifest.json)：版本状态及证据。
- [未来变更](changes/README.md)：v0.2.5 及之后的候选需求。
- [S2 SoloSales 客服试点](changes/backlog/S2-solosales-support-requirements.md)：已确认的未来需求及分阶段交付计划，尚未实施或分配发布版本号。
- [文档治理规则](governance/rules.md)：编号、状态、维护和验证约束。
- [旧文档迁移记录](legacy/README.md)：92 个源文件的哈希与去向。

根目录 [README](../README.md) 是项目使用入口；不得在根 README 和这里重复维护同一事实。
