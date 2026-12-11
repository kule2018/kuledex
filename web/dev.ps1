# 本地前端开发服务器启动脚本（PowerShell 沙箱下避免长命令解析问题）。
# 用法： powershell -ExecutionPolicy Bypass -File web\dev.ps1
Set-Location -LiteralPath $PSScriptRoot
$env:FORCE_COLOR = '0'
& node "node_modules\vite\bin\vite.js" --host --port 5173
