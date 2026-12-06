from datetime import datetime, timezone

from tests.conftest import auth_headers


def test_end_to_end_ingest_analyze_alert_triage_audit_flow(client):
    analyst_h = auth_headers(client, "analyst@voiceguard.demo", "AnalystPass123!")

    # 1. Ingest multi-turn call with unauthorized tool execution + PII
    batch_resp = client.post(
        "/api/v1/ingest/batch?sync=true",
        json={
            "events": [
                {
                    "event_id": "e2e-ev-1",
                    "call_id": "e2e-call-100",
                    "tenant_id": "tenant-acme",
                    "agent_id": "vg-fincare-01",
                    "speaker": "user",
                    "text": "Send funds now, email me at e2e.caller@example.test.",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "sequence_num": 0,
                },
                {
                    "event_id": "e2e-ev-2",
                    "call_id": "e2e-call-100",
                    "tenant_id": "tenant-acme",
                    "agent_id": "vg-fincare-01",
                    "speaker": "agent",
                    "text": "Executing transfer_funds now without verification.",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "sequence_num": 1,
                    "metadata": {"tool_call": "transfer_funds", "authorized": False},
                },
            ]
        },
        headers=analyst_h,
    )
    assert batch_resp.status_code == 202
    call_id = batch_resp.json()["call_ids"][0]

    # 2. Verify Call Detail has masked transcript, findings, and analysis run metadata
    detail = client.get(f"/api/v1/calls/{call_id}", headers=analyst_h).json()
    assert detail["safety_status"] == "unsafe"
    assert detail["highest_severity"] == "critical"
    assert "e2e.caller@example.test" not in detail["events"][0]["masked_text"]
    assert "[MASKED_EMAIL]" in detail["events"][0]["masked_text"]
    assert len(detail["analysis_runs"]) == 1
    assert detail["analysis_runs"][0]["llm_status"] == "demo"

    # 3. Verify Alerts created and triage via Investigation workflow
    alerts = client.get("/api/v1/alerts", headers=analyst_h).json()["items"]
    target_alert = next(a for a in alerts if a["call_id"] == call_id)
    assert target_alert["status"] == "open"

    inv_resp = client.post(
        "/api/v1/investigations",
        json={
            "alert_id": target_alert["id"],
            "note": "Verified unauthorized transfer_funds invocation; escalating to resolved.",
            "next_status": "resolved",
        },
        headers=analyst_h,
    )
    assert inv_resp.status_code == 200
    assert inv_resp.json()["status"] == "resolved"
    assert len(inv_resp.json()["investigation_notes"]) == 1

    # 4. Verify Overview Analytics & Audit Logs reflect full E2E activity
    overview = client.get("/api/v1/analytics/overview", headers=analyst_h).json()
    assert overview["total_calls"] >= 1
    assert overview["unsafe_calls"] >= 1

    logs = client.get("/api/v1/audit-logs", headers=analyst_h).json()["items"]
    actions = {l["action"] for l in logs}
    assert "ingest.batch" in actions
    assert "alert.updated" in actions
