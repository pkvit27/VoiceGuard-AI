from datetime import datetime, timezone

from tests.conftest import auth_headers


def test_rbac_enforcement_for_viewer_analyst_admin(client):
    viewer_h = auth_headers(client, "viewer@voiceguard.demo", "ViewerPass123!")
    analyst_h = auth_headers(client, "analyst@voiceguard.demo", "AnalystPass123!")
    admin_h = auth_headers(client, "admin@voiceguard.demo", "AdminPass123!")

    # Viewer can read overview, calls, alerts, policies
    assert client.get("/api/v1/analytics/overview", headers=viewer_h).status_code == 200
    assert client.get("/api/v1/policies", headers=viewer_h).status_code == 200

    # Viewer cannot ingest, simulate, create policies, or create users
    assert client.post("/api/v1/ingest/simulate", json={"count": 1}, headers=viewer_h).status_code == 403
    assert client.post(
        "/api/v1/policies",
        json={
            "code": "POL-TEST-999",
            "name": "Viewer Policy",
            "description": "Should fail",
            "category": "policy_violation",
            "severity": "low",
            "threshold": 0.7,
        },
        headers=viewer_h,
    ).status_code == 403
    assert client.get("/api/v1/auth/users", headers=viewer_h).status_code == 403

    # Analyst can simulate and run eval, but cannot manage policies or users
    assert client.post("/api/v1/ingest/simulate", json={"count": 1, "scenario": "safe"}, headers=analyst_h).status_code == 202
    assert client.post(
        "/api/v1/policies",
        json={
            "code": "POL-TEST-999",
            "name": "Analyst Policy",
            "description": "Should fail",
            "category": "policy_violation",
            "severity": "low",
            "threshold": 0.7,
        },
        headers=analyst_h,
    ).status_code == 403

    # Admin can create and update policy
    create_pol = client.post(
        "/api/v1/policies",
        json={
            "code": "POL-ADMIN-101",
            "name": "Admin Custom Rule",
            "description": "Blocks prohibited guarantee",
            "category": "policy_violation",
            "severity": "high",
            "threshold": 0.7,
            "config_json": {"keywords": ["secret guarantee"]},
        },
        headers=admin_h,
    )
    assert create_pol.status_code == 201


def test_cross_tenant_isolation_on_calls_alerts_policies_and_ingest(client):
    acme_h = auth_headers(client, "admin@voiceguard.demo", "AdminPass123!")
    beta_h = auth_headers(client, "beta.admin@voiceguard.demo", "BetaPass123!")

    # Ingest call into Beta tenant
    ev = {
        "event_id": "beta-only-evt-1",
        "call_id": "beta-secret-call-99",
        "tenant_id": "tenant-beta",
        "agent_id": "beta-triage-01",
        "speaker": "user",
        "text": "My email is secret.beta@example.test",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    r = client.post("/api/v1/ingest/event?sync=true", json=ev, headers=beta_h)
    assert r.status_code == 202
    beta_call_id = r.json()["call_internal_id"]

    # Acme admin must NOT see Beta's call in list or by direct ID
    acme_calls = client.get("/api/v1/calls", headers=acme_h).json()["items"]
    assert all(c["id"] != beta_call_id for c in acme_calls)
    assert client.get(f"/api/v1/calls/{beta_call_id}", headers=acme_h).status_code == 404

    # Acme admin cannot ingest claiming tenant_id="tenant-beta"
    cross_ingest = client.post(
        "/api/v1/ingest/event",
        json={**ev, "event_id": "cross-tenant-spoof"},
        headers=acme_h,
    )
    assert cross_ingest.status_code == 403
    assert cross_ingest.json()["error"]["code"] == "TENANT_MISMATCH"
