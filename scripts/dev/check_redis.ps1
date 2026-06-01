# CustomerService 本机 Redis 检查脚本
# 开发日期：2026-06-01
# 版本号：v0.2.1
# 功能变化：检查 redis-cli 和本机 Redis ping，失败时提示非 Docker 替代方案。

param(
    [string]$HostName = "127.0.0.1",
    [int]$Port = 6379
)

$ErrorActionPreference = "Stop"

function Resolve-RedisCli {
    $command = Get-Command redis-cli -ErrorAction SilentlyContinue
    if ($null -ne $command) {
        return $command.Source
    }

    $npmRedisCli = Join-Path $env:APPDATA "npm\redis-cli.cmd"
    if (Test-Path $npmRedisCli) {
        return $npmRedisCli
    }

    return $null
}

$redisCli = Resolve-RedisCli
if ([string]::IsNullOrWhiteSpace($redisCli)) {
    Write-Error "redis-cli was not found. Install Redis/Memurai, expose redis-cli in PATH, or use a compatible CLI wrapper. For temporary local API-only debugging, set concurrency.mode: disabled in config.yaml."
    exit 1
}

try {
    $result = & $redisCli -h $HostName -p $Port ping 2>&1
    if ($LASTEXITCODE -ne 0 -or ($result -join "`n") -notmatch "PONG") {
        throw "Unexpected redis-cli ping response: $result"
    }

    Write-Output "Redis is available at ${HostName}:${Port}"
    exit 0
}
catch {
    Write-Host "Redis check failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Options:" -ForegroundColor Yellow
    Write-Host "1. Install Redis or Memurai and start a local Redis server."
    Write-Host "2. Start Redis on ${HostName}:${Port}."
    Write-Host "3. For temporary API-only debugging, set concurrency.mode: disabled in config.yaml."
    exit 1
}
