# 阶段 2 学习记录：配置系统

版本：v0.1.0  
开发日期：2026-05-26  
关联任务：阶段 2 - 配置系统

## 本阶段目标

本阶段实现 `.env` 与 `config.yaml` 配置读取，让智能客服服务可以通过参数控制模型、知识库、模板和安全策略。

完成内容：

- 新增 `src/customer_service/core/config.py`。
- 新增 `src/customer_service/core/errors.py`。
- 新增 `tests/test_config.py`。
- 同步新增 `learning-code/customer_service/core/` 学习镜像。
- 支持读取 LLM、knowledge、templates、security 配置。
- 支持服务间 token 和 HMAC secret 必填校验。

## Python 知识点

### 1. `Mapping[str, str]`

`Mapping[str, str]` 表示“只读字典接口”。函数只需要读取环境变量，不需要修改调用方传入的字典，所以使用 `Mapping` 比直接使用 `dict` 更宽松。

### 2. `Path`

`pathlib.Path` 是 Python 标准库中的路径对象，比字符串路径更适合跨平台处理文件。

```python
config_file = Path("config.yaml")
config_file.exists()
config_file.read_text(encoding="utf-8")
```

### 3. 私有辅助函数

以下划线开头的函数，例如 `_read_config_file`，表示它是模块内部辅助函数。Python 不会强制禁止外部调用，但这是给开发者看的约定。

## Pydantic 知识点

### 1. `BaseModel`

Pydantic 的 `BaseModel` 可以自动做类型校验和类型转换。

例如：

```python
class LLMConfig(BaseModel):
    timeout_seconds: int = Field(default=20, ge=1)
```

如果配置里传入 `timeout_seconds: 0`，Pydantic 会报错，因为 `ge=1` 表示必须大于等于 1。

### 2. `HttpUrl`

`HttpUrl` 用于校验 URL 字段，例如 `base_url` 和 `host_search_url`。它可以提前发现配置中的 URL 拼写错误。

### 3. `Field(default_factory=list)`

列表类型不要直接写 `allowlist_fields: list[str] = []`，因为可变默认值可能造成多个对象共享同一个列表。

正确写法：

```python
allowlist_fields: list[str] = Field(default_factory=list)
```

## 配置安全知识点

### 1. 密钥不写入 `config.yaml`

`config.yaml` 只保存环境变量名：

```yaml
security:
  bearer_token_env: CUSTOMER_SERVICE_API_TOKEN
  hmac_secret_env: CUSTOMER_SERVICE_HMAC_SECRET
```

真实密钥放在 `.env` 或部署平台环境变量里。这样可以避免把 token 提交到代码仓库。

### 2. 启动期失败优于运行期失败

如果服务 token 缺失，`load_config` 会立即抛出 `ConfigError`。这比等到用户请求进来后才失败更容易排查。

## YAML 读取策略

生产环境优先使用 PyYAML：

```python
import yaml
loaded = yaml.safe_load(content)
```

当前开发环境暂时没有安装 PyYAML，所以代码内保留了一个受限 YAML 解析器 `_parse_limited_yaml`。它只支持本项目配置示例需要的简单结构：

- 顶层 section。
- 二级 key/value。
- 字符串、数字、布尔、null。
- 简单列表。

后续依赖安装成功后，真实运行会自动使用 PyYAML。

## 调试命令

### 检查配置模块能否导入

```bash
python -c "from src.customer_service.core.config import load_config; print(load_config)"
```

### 用 Python 直接加载配置

```bash
python -c "from src.customer_service.core.config import load_config; c=load_config('config.yaml.example', env_file='.env.example'); print(c.llm.provider)"
```

### 运行配置测试

```bash
python -m pytest tests/test_config.py
```

## 常见错误与排查

### 1. `配置文件不存在`

原因：没有创建 `config.yaml`，或者启动目录不正确。

解决方式：

```bash
copy config.yaml.example config.yaml
```

### 2. `缺少必要服务 token`

原因：`CUSTOMER_SERVICE_API_TOKEN` 或 `CUSTOMER_SERVICE_HMAC_SECRET` 未设置。

排查顺序：

1. 检查 `.env` 是否存在。
2. 检查 `.env` 中变量名是否和 `config.yaml` 的 `security.*_env` 一致。
3. 检查部署平台是否注入了环境变量。

### 3. `No module named yaml`

原因：未安装 PyYAML。

当前代码会自动降级到受限解析器，但生产环境仍建议安装完整依赖：

```bash
python -m pip install -e .[dev]
```

## 日志样例

后续接入启动日志后，配置成功可以输出类似信息：

```text
INFO config loaded provider=deepseek model=deepseek-chat host_knowledge=true
```

配置失败可以输出：

```text
ERROR config failed reason="缺少必要服务 token：CUSTOMER_SERVICE_API_TOKEN"
```