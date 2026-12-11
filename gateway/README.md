# Kodex Gateway

FastAPI 管理后台 API + OpenAI 兼容 AI Gateway。

## 启动

```bash
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Swagger：`http://localhost:8000/docs`
- 健康检查：`http://localhost:8000/health`

## 演示账号

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| admin@kodex.local | Kodex123456 | 平台超管 |
| deptadmin@kodex.local | Kodex123456 | 部门管理员 |
| developer@kodex.local | Kodex123456 | 普通用户 |
| auditor@kodex.local | Kodex123456 | 只读审计员 |

## 演示 VK

```text
sk-lm-demo0123aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
```

仅用于本地联调；库中只保存前缀与加盐 SHA256 哈希。

## 调用示例

```bash
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-lm-demo0123aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" \
  -H "Content-Type: application/json" \
  -H "X-Request-Id: req-demo-0001" \
  -d '{"model":"llm-chat-pro","messages":[{"role":"user","content":"你好"}]}'
```

流式请求增加 `"stream": true`，结束前会收到包含 `lm_usage` 的平台汇总帧。

## 测试

```bash
uv run pytest
uv run ruff check app
```

## 配置

敏感项只从环境变量或 `.env` 读取，参见 `.env.example`。默认 SQLite 文件为 `data/gateway.db`，启动时自动建表并写入种子数据。
