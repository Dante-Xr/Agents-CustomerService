# CustomerService 学习笔记目录

## 目录用途

本目录用于记录 CustomerService 开发过程中的 Python、FastAPI、LangChain 学习笔记和调试记录。它与代码注释互补：

- 代码注释解释某个模块、类、函数为什么这样写。
- 学习笔记解释某个阶段如何设计、如何调试、遇到问题如何排查。

## 推荐文件命名

```text
phase-01-project-scaffold.md
phase-02-config-system.md
phase-03-llm-factory.md
phase-04-security-redaction.md
phase-05-local-knowledge.md
phase-06-host-knowledge-adapter.md
phase-07-template-system.md
phase-08-low-token-rules.md
phase-09-chat-api.md
phase-10-solosales-integration.md
phase-11-docker-runtime.md
phase-12-final-verification.md
```

## 每篇学习笔记模板

```markdown
# 阶段 N：阶段名称

## 本阶段目标

## Python 知识点

## FastAPI / LangChain 知识点

## 本阶段关键文件

## 调试命令

## 常见错误和排查方法

## 日志样例

## 测试说明

## 下一阶段学习重点
```

## 调试记录建议

记录调试问题时，尽量包含：

- 触发问题的命令。
- 错误日志原文。
- 初步判断。
- 验证命令。
- 最终原因。
- 修复方式。
- 学到的 Python / LangChain 知识点。

## 与代码目录的关系

- `src/` 是运行版源码。
- `learning-code/` 是学习镜像代码。
- `tests/` 只测试 `src/`。
- 本目录只写学习笔记，不作为运行依赖。
