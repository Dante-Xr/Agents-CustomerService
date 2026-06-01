# CustomerService 本机 API + worker 启动脚本
# 开发日期：2026-06-01
# 版本号：v0.2.1
# 功能变化：Redis 检查通过后，在独立 PowerShell 窗口启动 API 和 worker。

$ErrorActionPreference = "Stop"

$checkScript = Join-Path $PSScriptRoot "check_redis.ps1"
& $checkScript
if ($LASTEXITCODE -ne 0) {
    Write-Host "Redis is not available. Worker will not be started. Start Redis first, or temporarily set concurrency.mode: disabled for API-only debugging." -ForegroundColor Red
    exit 1
}

$apiScript = Join-Path $PSScriptRoot "start_api.ps1"
$workerScript = Join-Path $PSScriptRoot "start_worker.ps1"
$projectRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..")

Start-Process powershell -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", $apiScript) -WorkingDirectory $projectRoot
Start-Process powershell -ArgumentList @("-NoExit", "-ExecutionPolicy", "Bypass", "-File", $workerScript) -WorkingDirectory $projectRoot

Write-Host "CustomerService local dev started: API http://127.0.0.1:8001, worker in a separate window."
