# Phase 33：配置写锁与审计增强

版本：v0.2.4  
日期：2026-06-12  
关联任务：v0.2.4 M8 - 配置写锁与审计增强

## 本阶段目标

本阶段增强管理配置保存的可靠性和审计能力：

- 保存 `config.yaml` 时使用本地 lock 文件避免并发覆盖。
- 成功保存后返回并记录 `config_sha256`。
- 审计日志补充 `request_id`、`tenant_id`、`task_id`。
- 仍然不记录 token、secret 或配置正文。

## 本次完成内容

- 在 [config_service.py](../../../src/customer_service/admin/config_service.py) 中新增 `ConfigLockError`。
- 新增 `config.yaml.lock` 文件锁。
- 保存配置时继续保持备份 + 临时文件 + `os.replace()` 原子替换。
- 在 [admin_config.py](../../../src/customer_service/api/admin_config.py) 中将锁冲突映射为 HTTP 423。
- 管理审计日志新增 request、tenant、task 和 config hash 字段。
- 同步 `learning-code/` 学习镜像。

## 文件锁机制

保存配置时会尝试创建：

```text
config.yaml.lock
```

创建方式使用：

```python
os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
```

这个组合可以保证 lock 文件创建是原子的：

- 创建成功：当前请求获得写锁。
- 文件已存在：说明另一个保存操作正在进行，当前请求返回 423。

保存结束后，无论成功还是失败，都会尝试删除 lock 文件。

## 为什么仍然需要原子写

文件锁解决的是“并发保存互相覆盖”的问题。

原子写解决的是“写到一半进程中断导致 config.yaml 损坏”的问题。

当前保存流程是：

1. 获取 `config.yaml.lock`。
2. 如果已有 `config.yaml`，写入 `config.yaml.bak`。
3. 写入 `config.yaml.tmp`。
4. 使用 `os.replace()` 替换 `config.yaml`。
5. 删除临时文件。
6. 删除 lock 文件。

## 审计字段

管理配置审计日志现在包含：

- `action`
- `result`
- `subject`
- `mode`
- `read_only`
- `request_id`
- `tenant_id`
- `task_id`
- `config_sha256`

`config_sha256` 只用于定位配置版本，不记录配置正文。

成功日志示例：

```text
action=admin_config.update result=success subject=admin mode=standalone_admin read_only=false request_id=req-admin-1 tenant_id=tenant-admin task_id=- config_sha256=<hash>
```

## 安全边界

审计日志不能记录：

- Admin token。
- Service token。
- HMAC secret。
- LLM API key。
- Redis URL 明文。
- 完整配置正文。

配置保存接口仍然拒绝提交 `service_token`、`hmac_secret`、`admin_token` 等 secret 明文字段。

## 调试命令

局部测试：

```powershell
python -m pytest -q tests/test_admin_config_console.py::test_admin_config_api_writes_sanitized_audit_logs
python -m pytest -q tests/test_admin_config_console.py::test_admin_config_api_rejects_save_when_config_lock_exists
```

手动模拟锁冲突：

```powershell
Set-Content .\config.yaml.lock "locked"
```

然后通过管理配置 API 保存配置，预期返回 HTTP 423。测试结束后删除：

```powershell
Remove-Item .\config.yaml.lock
```

## 常见错误

1. 保存配置返回 423。
   - 检查是否存在残留 `config.yaml.lock`。
   - 确认是否有另一个保存请求正在执行。

2. 保存成功但没有备份。
   - 只有目标 `config.yaml` 已存在时才会生成 `config.yaml.bak`。

3. 审计日志中没有 request_id。
   - 调用方可以传 `X-Request-Id`。
   - 如果启用了 trace middleware，也可以复用 `request.state.trace_id`。

4. 审计日志出现 secret。
   - 这是安全缺陷，应立即修复测试和日志字段。
