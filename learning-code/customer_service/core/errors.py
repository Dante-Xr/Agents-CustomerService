"""
开发日期：2026-05-26
版本号：v0.1.0
关联任务：阶段 2 - 配置系统
功能变化：
1. 新增 ConfigError 学习镜像。
2. 解释为什么配置错误要使用独立异常类型。

学习说明：
自定义异常可以让调用方区分“配置错误”和普通运行错误。
例如启动阶段发现 API token 缺失时，应该明确告诉开发者是配置问题，
而不是抛出模糊的 RuntimeError 或 KeyError。
"""


class ConfigError(RuntimeError):
    """
    配置加载或校验失败时抛出的异常。

    学习说明：
    ConfigError 继承 RuntimeError，表示这是运行前或运行期发现的问题。
    后续 main.py 可以捕获这个异常，并输出清晰的启动失败日志。

    参数：
        message: 异常消息，由 RuntimeError 接收。

    调试建议：
        看到 ConfigError 时，优先检查 .env、config.yaml 和环境变量名是否一致。
    """