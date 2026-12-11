# 本地后端网关启动脚本（PowerShell 沙箱下避免长命令解析问题）。
# 用法： powershell -ExecutionPolicy Bypass -File gateway\dev.ps1
Set-Location -LiteralPath $PSScriptRoot
$env:FORCE_COLOR = '0'
& uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
