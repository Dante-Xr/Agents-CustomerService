# 阶段 21 学习记录：Worker 可靠消费

- 版本：v0.2.2
- 开发日期：2026-06-02
- 关联任务：v0.2.2 M7 - Worker 可靠消费

## 本阶段目标

把 worker 从“取出任务直接执行”改成“有 processing queue、ack、重试和死信队列”的可靠消费模式。

这一阶段解决的是“worker 崩了以后任务不会消失”。

## 本次完成内容

- 引入 processing queue。
- 引入 ack 机制。
- 引入 visibility timeout 的恢复思路。
- 引入 retry count。
- 引入 dead letter queue。
- 增加取消任务前置检查。

## 涉及文件

- [src/customer_service/concurrency/queue.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/queue.py)
- [src/customer_service/concurrency/worker.py](D:/coding/codex-project/Agents/CustomerService/src/customer_service/concurrency/worker.py)

## Python / Redis 知识点

### 1. 只用 `lpop` 不够

如果 worker `lpop` 出任务后崩溃，任务就从队列里消失了，但实际没处理完。

### 2. Processing queue

任务从等待队列移入 processing queue，表示它已经被某个 worker 接手。

### 3. Ack

任务成功处理后再从 processing queue 移除，表示确认完成。

### 4. Retry 和 DLQ

失败后可以重试，超过阈值就进入死信队列供人工排查。

## 调试命令

```powershell
python -m pytest tests/test_worker.py -k "cancel"
python -m pytest tests/test_worker.py -k "retry"
```

## 常见错误

### 1. 任务丢失

说明任务只是从等待队列删除了，但没有进入可靠处理链路。

### 2. 任务一直停在 queued

说明 worker 没运行，或者队列和 worker 使用的 key 不一致。

### 3. 取消不生效

worker 取任务后没有重新检查任务状态，或者取消状态没有写回正确位置。

## 排查思路

先看任务是在等待队列、processing queue 还是 dead letter queue，再看 worker 是否真的在跑。

## 验收结果

本阶段完成了 worker 的可靠消费链路，让任务不会因为单次崩溃或失败直接丢失。
