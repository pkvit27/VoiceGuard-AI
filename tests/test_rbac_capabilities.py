from fastapi.testclient import TestClient

from tests.conftest import auth_headers


def test_role_permissions_matrix_and_enforcement(client: TestClient, seeded_tenants: dict):
    admin_hdrs = auth_headers(client, "admin@voiceguard.demo", "AdminPass123!")
    analyst_hdrs = auth_headers(client, "analyst@voiceguard.demo", "AnalystPass123!")
    viewer_hdrs = auth_headers(client, "viewer@voiceguard.demo", "ViewerPass123!")

    # /auth/me & /auth/permissions return exact role capability grants
    me_viewer = client.get("/api/v1/auth/me", headers=viewer_hdrs)
    assert me_viewer.status_code == 200
    assert "overview:read" in me_viewer.json()["permissions"]
    assert "governance:verify" not in me_viewer.json()["permissions"]

    perm_analyst = client.get("/api/v1/auth/permissions", headers=analyst_hdrs)
    assert perm_analyst.status_code == 200
    pdata = perm_analyst.json()
    assert pdata["active_role"] == "analyst"
    assert "governance:verify" in pdata["granted"]
    assert "policies:write" not in pdata["granted"]
    assert "users:manage" not in pdata["granted"]

    agent_id = seeded_tenants["agent1"].id

    # Viewer: read endpoints succeed, mutations return 403 INSUFFICIENT_PERMISSION
    assert client.get("/api/v1/analytics/overview", headers=viewer_hdrs).status_code == 200
    assert client.get("/api/v1/calls", headers=viewer_hdrs).status_code == 200
    assert client.get("/api/v1/alerts", headers=viewer_hdrs).status_code == 200
    assert client.get("/api/v1/policies", headers=viewer_hdrs).status_code == 200
    assert client.get("/api/v1/governance/events", headers=viewer_hdrs).status_code == 200
    assert client.get("/api/v1/reports/export?format=csv", headers=viewer_hdrs).status_code == 200

    denied_viewer = client.post(
        "/api/v1/governance/verify-action",
        headers=viewer_hdrs,
        json={"agent_id": "vg-fincare-01", "tool_name": "check_balance", "authorized": True},
    )
    assert denied_viewer.status_code == 403
    assert denied_viewer.json()["error"]["code"] == "INSUFFICIENT_PERMISSION"

    assert (
        client.patch(
            f"/api/v1/agents/{agent_id}/containment",
            headers=viewer_hdrs,
            json={"containment_status": "restricted"},
        ).status_code
        == 403
    )
    assert client.post("/api/v1/evaluation/run", headers=viewer_hdrs).status_code == 403
    assert client.get("/api/v1/auth/users", headers=viewer_hdrs).status_code == 403
    assert client.get("/api/v1/auth/api-keys", headers=viewer_hdrs).status_code == 403

    # Analyst: security operations succeed; policy writes, user mgmt, and API keys are denied
    assert (
        client.post(
            "/api/v1/governance/verify-action",
            headers=analyst_hdrs,
            json={"agent_id": "vg-fincare-01", "tool_name": "check_balance", "authorized": True},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/agents/{agent_id}/containment",
            headers=analyst_hdrs,
            json={"containment_status": "restricted", "reason": "Analyst containment test"},
        ).status_code
        == 200
    )
    assert client.post("/api/v1/evaluation/run", headers=analyst_hdrs).status_code == 200
    assert (
        client.post(
            "/api/v1/policies",
            headers=analyst_hdrs,
            json={
                "code": "POL-ANALYST-DENIED",
                "name": "Should fail",
                "description": "Analysts cannot write policies",
                "category": "policy_violation",
                "severity": "medium",
                "threshold": 0.7,
                "enabled": True,
                "keywords": ["test"],
            },
        ).status_code
        == 403
    )
    assert client.get("/api/v1/auth/users", headers=analyst_hdrs).status_code == 403
    assert client.get("/api/v1/auth/api-keys", headers=analyst_hdrs).status_code == 403

    # Verify RBAC denial was recorded in immutable audit logs
    audit_resp = client.get("/api/v1/audit-logs?action=rbac.access_denied", headers=admin_hdrs)
    assert audit_resp.status_code == 200
    assert audit_resp.json()["total"] >= 1


def test_admin_user_role_management_and_self_lockout_guard(client: TestClient, seeded_tenants: dict):
    admin_hdrs = auth_headers(client, "admin@voiceguard.demo", "AdminPass123!")
    beta_hdrs = auth_headers(client, "beta.admin@voiceguard.demo", "BetaPass123!")

    admin_id = seeded_tenants["admin"].id
    viewer_id = seeded_tenants["viewer"].id

    # Admin cannot demote or disable self
    self_demote = client.patch(
        f"/api/v1/auth/users/{admin_id}",
        headers=admin_hdrs,
        json={"role": "viewer"},
    )
    assert self_demote.status_code == 400
    assert self_demote.json()["error"]["code"] == "SELF_LOCKOUT_PREVENTED"

    # Cross-tenant admin cannot modify Acme user
    cross_tenant = client.patch(
        f"/api/v1/auth/users/{viewer_id}",
        headers=beta_hdrs,
        json={"role": "admin"},
    )
    assert cross_tenant.status_code == 404

    # Promote viewer -> analyst, verify new permission immediately on login
    promoted = client.patch(
        f"/api/v1/auth/users/{viewer_id}",
        headers=admin_hdrs,
        json={"role": "analyst"},
    )
    assert promoted.status_code == 200
    assert promoted.json()["role"] == "analyst"

    promoted_hdrs = auth_headers(client, "viewer@voiceguard.demo", "ViewerPass123!")
    assert (
        client.post(
            "/api/v1/governance/verify-action",
            headers=promoted_hdrs,
            json={"agent_id": "vg-fincare-01", "tool_name": "check_balance", "authorized": True},
        ).status_code
        == 200
    )

    # Disable account and confirm login is rejected
    disabled = client.patch(
        f"/api/v1/auth/users/{viewer_id}",
        headers=admin_hdrs,
        json={"is_active": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False

    login_disabled = client.post(
        "/api/v1/auth/login",
        json={"email": "viewer@voiceguard.demo", "password": "ViewerPass123!"},
    )
    assert login_disabled.status_code == 403
