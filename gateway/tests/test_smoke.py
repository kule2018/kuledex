"""端到端冒烟测试：覆盖认证、RBAC、VK、网关、SSE 与配额。"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.seed import DEMO_VK

ADMIN = {"username": "admin@kodex.local", "password": "Kodex123456"}
USER = {"username": "developer@kodex.local", "password": "Kodex123456"}


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def token(client: TestClient, credential: dict[str, str]) -> str:
    resp = client.post("/api/auth/login", json=credential)
    assert resp.status_code == 200, resp.text
    return str(resp.json()["data"]["access_token"])


def auth(access: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access}"}


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_login_and_me(client: TestClient) -> None:
    access = token(client, ADMIN)
    resp = client.get("/api/admin/auth/me", headers=auth(access))
    assert resp.status_code == 200
    assert resp.json()["data"]["role"] == "platform_admin"


def test_rbac_denies_normal_user(client: TestClient) -> None:
    access = token(client, USER)
    resp = client.get("/api/admin/tokens", headers=auth(access))
    assert resp.status_code == 403
    assert resp.json()["code"] == "PERM_DENIED"


def test_vk_plain_once_and_reset(client: TestClient) -> None:
    admin = token(client, ADMIN)
    created = client.post(
        "/api/admin/tokens",
        headers=auth(admin),
        json={"name": "pytest-key", "owner_user_id": 3, "dept_id": 3, "project_id": 1, "allowed_models": ["llm-fast"]},
    )
    assert created.status_code == 200, created.text
    plain = created.json()["data"]["plain_key"]
    assert plain.startswith("sk-lm-")
    token_id = created.json()["data"]["id"]
    detail = client.get(f"/api/admin/tokens/{token_id}", headers=auth(admin))
    assert "plain_key" not in detail.json()["data"]
    reset = client.post(f"/api/admin/tokens/{token_id}/reset-key", headers=auth(admin))
    assert reset.status_code == 200
    assert reset.json()["data"]["plain_key"].startswith("sk-lm-")
    assert reset.json()["data"]["plain_key"] != plain
    old = client.get("/v1/models", headers={"Authorization": f"Bearer {plain}"})
    assert old.status_code == 401


def test_gateway_chat_and_usage(client: TestClient) -> None:
    headers = {"Authorization": f"Bearer {DEMO_VK}"}
    models = client.get("/v1/models", headers=headers)
    assert models.status_code == 200, models.text
    assert len(models.json()["data"]) > 0
    usage = client.get("/v1/usage/self", headers=headers)
    assert usage.status_code == 200
    assert usage.json()["quotas"]
    resp = client.post(
        "/v1/chat/completions",
        headers={**headers, "X-Request-Id": "req-pytest-0001"},
        json={"model": "llm-chat-pro", "messages": [{"role": "user", "content": "你好，Kodex"}]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["choices"][0]["message"]["content"]
    assert body["usage"]["total_tokens"] > 0
    assert resp.headers["X-Request-Id"] == "req-pytest-0001"
    assert resp.headers["X-LM-Cost"]


def test_gateway_sse(client: TestClient) -> None:
    resp = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {DEMO_VK}", "X-Request-Id": f"req-pytest-sse-{uuid.uuid4().hex}"},
        json={"model": "llm-chat-pro", "messages": [{"role": "user", "content": "流式测试"}], "stream": True},
    )
    assert resp.status_code == 200, resp.text
    assert "text/event-stream" in resp.headers["content-type"]
    assert '"lm_usage"' in resp.text
    assert "[DONE]" in resp.text


def test_unauthorized_model(client: TestClient) -> None:
    admin = token(client, ADMIN)
    created = client.post(
        "/api/admin/tokens",
        headers=auth(admin),
        json={"name": "limited-key", "owner_user_id": 3, "dept_id": 3, "allowed_models": ["llm-fast"]},
    )
    plain = created.json()["data"]["plain_key"]
    resp = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {plain}", "X-Request-Id": f"req-pytest-forbidden-{uuid.uuid4().hex}"},
        json={"model": "llm-vision-pro", "messages": [{"role": "user", "content": "test"}]},
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "PERM_DENIED"


def test_quota_no_overrun(client: TestClient) -> None:
    admin = token(client, ADMIN)
    created = client.post(
        "/api/admin/tokens",
        headers=auth(admin),
        json={
            "name": "quota-key",
            "owner_user_id": 3,
            "dept_id": 3,
            "allowed_models": ["llm-fast"],
            "token_limit": 300,
            "request_limit": 3,
        },
    )
    plain = created.json()["data"]["plain_key"]
    statuses = []
    for idx in range(8):
        resp = client.post(
            "/v1/chat/completions",
            headers={"Authorization": f"Bearer {plain}", "X-Request-Id": f"req-pytest-quota-{idx}"},
            json={"model": "llm-fast", "messages": [{"role": "user", "content": "配额测试"}]},
        )
        statuses.append(resp.status_code)
    assert statuses.count(200) <= 3
    assert 429 in statuses


def test_idempotent_request(client: TestClient) -> None:
    headers = {"Authorization": f"Bearer {DEMO_VK}", "X-Request-Id": "req-pytest-idempotent"}
    body = {"model": "llm-chat-pro", "messages": [{"role": "user", "content": "幂等"}]}
    first = client.post("/v1/chat/completions", headers=headers, json=body)
    second = client.post("/v1/chat/completions", headers=headers, json=body)
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert first.json()["id"] == second.json()["id"]


def test_audit_and_reveal(client: TestClient) -> None:
    admin = token(client, ADMIN)
    rows = client.get("/api/admin/audit/list", headers=auth(admin))
    assert rows.status_code == 200
    assert rows.json()["data"]["total"] > 0
    reveal = client.post("/api/admin/audit/req-pytest-0001/reveal", headers=auth(admin))
    assert reveal.status_code == 200
    assert reveal.json()["data"]["reveal_count"] >= 1
