# CustomerService 本机冒烟测试脚本
# 开发日期：2026-06-01
# 版本号：v0.2.1
# 功能变化：检查 health、queued chat 和 concurrency metrics。

param(
    [string]$BaseUrl = "http://127.0.0.1:8001"
)

$ErrorActionPreference = "Stop"

Write-Host "Checking /health"
$health = Invoke-RestMethod -Method Get -Uri "$BaseUrl/health"
if ($null -eq $health.status) {
    throw "Health response does not include status."
}

Write-Host "Checking /v1/chat queue response"
$body = @{
    tenant_id = "local-dev"
    user_id = "smoke-user"
    session_id = "smoke-session"
    message = "请介绍一下品牌故事和售后政策"
} | ConvertTo-Json

$chat = Invoke-RestMethod -Method Post -Uri "$BaseUrl/v1/chat" -Body $body -ContentType "application/json"
if ($chat.answer_mode -ne "queued") {
    throw "Expected queued answer_mode, got $($chat.answer_mode). If Redis is unavailable or concurrency.mode is disabled, this endpoint may return fallback/direct instead."
}

Write-Host "Checking /v1/metrics/concurrency"
$metrics = Invoke-RestMethod -Method Get -Uri "$BaseUrl/v1/metrics/concurrency"
if ($null -eq $metrics.queue_length) {
    throw "Metrics response does not include queue_length."
}

Write-Host "Smoke chat passed. queue_length=$($metrics.queue_length)"
