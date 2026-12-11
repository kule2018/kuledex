# Kodex — 企业级 AI 模型统一接入与资源治理平台

统一接入 DeepSeek、OpenAI、Claude、Gemini、通义千问等模型，提供 OpenAI 兼容网关、虚拟 Key、四级配额、成本核算、调用审计、风险告警与 RBAC 治理后台。

## 功能

- 运营概览：Token、调用量、成本、告警、风险指标与趋势
- Token 管理：虚拟 Key 签发/重置/暂停/回收、批量操作、模型白名单、额度管控
- 用量统计：多维度汇总、趋势、排名、明细与异步导出
- 调用审计：Request ID 全链路追踪、脱敏预览、授权查看留痕
- 风险事件：规则化检测、评分、处理闭环
- 告警中心：事件历史、规则 CRUD、抑制与通知测试
- 组织管理：部门树、用户、项目、配额分配
- 系统设置：主账号、限流、熔断阈值、通知渠道、操作日志
- AI Gateway：`/v1/chat/completions` 非流式/SSE、Usage 归一、成本核算、熔断降级、价格快照

## 目录

```text
gateway/   FastAPI 后端与 AI Gateway
web/       Vue3 + TypeScript + Element Plus 管理后台
deploy/    Nginx / Prometheus 配置
docs/      需求、接入指南、交付说明
```

## 快速启动

### 本地开发

```bash
# 后端
cd gateway
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 前端
cd web
npm.cmd install
npm.cmd run dev
```

打开 `http://localhost:5173`，Swagger 文档在 `http://localhost:8000/docs`。

### Docker

```bash
cp .env.example .env
docker compose up -d --build
```

Web 映射到 `http://localhost:5173`，API 映射到 `http://localhost:8000`。

## 演示账号

| 账号 | 密码 | 角色 |
| --- | --- | --- |
| admin@kodex.local | Kodex123456 | 平台超管 |
| deptadmin@kodex.local | Kodex123456 | 部门管理员 |
| developer@kodex.local | Kodex123456 | 普通用户 |
| auditor@kodex.local | Kodex123456 | 只读审计员 |

演示 VK（仅本地联调）：`sk-lm-demo0123aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`

## 文档

- [需求任务书](docs/企业级AI模型统一接入与资源治理平台.md)
- [业务方接入指南](docs/业务方接入指南.md)
- [交付说明与假设清单](docs/交付说明.md)
- [后端说明](gateway/README.md)
