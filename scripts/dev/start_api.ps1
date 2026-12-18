# CustomerService 本机 API 启动脚本
# 开发日期：2026-06-01
# 版本号：v0.2.1
# 功能变化：提供非 Docker 本机 FastAPI 开发入口。

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($env:CUSTOMER_SERVICE_CONFIG_FILE)) {
    $env:CUSTOMER_SERVICE_CONFIG_FILE = "config.yaml"
}

if ([string]::IsNullOrWhiteSpace($env:CUSTOMER_SERVICE_REDIS_URL)) {
    $env:CUSTOMER_SERVICE_REDIS_URL = "redis://127.0.0.1:6379/0"
}

Write-Host "Starting CustomerService API with $env:CUSTOMER_SERVICE_CONFIG_FILE"
python -m uvicorn src.customer_service.production:app --host 127.0.0.1 --port 8001 --reload
