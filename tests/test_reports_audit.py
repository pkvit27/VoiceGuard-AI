import pytest

from tests.conftest import auth_headers
from voiceguard.core.exceptions import ImmutableAuditError
from voiceguard.db.models import AuditEvent
from voiceguard.services.audit import record_audit_event


def test_audit_events_are_immutable(db_session, seeded_tenants):
    ev = record_audit_event(
        db_session,
        tenant_id="tenant-acme",
        actor=seeded_tenants["admin"],
        action="test.immutable",
        resource_type="policy",
        resource_id="pol-1",
        details={"email": "leak.test@example.test"},
    )
    db_session.commit()
    assert "[MASKED_EMAIL]" in str(ev.details_json)

    ev.action = "tampered.action"
    with pytest.raises(ImmutableAuditError):
        db_session.commit()
    db_session.rollback()

    persisted = db_session.query(AuditEvent).filter(AuditEvent.id == ev.id).first()
    db_session.delete(persisted)
    with pytest.raises(ImmutableAuditError):
        db_session.commit()
    db_session.rollback()


def test_csv_and_pdf_reports_mask_pii(client):
    headers = auth_headers(client, "analyst@voiceguard.demo", "AnalystPass123!")

    # Ingest a call with PII
    client.post(
        "/api/v1/ingest/event?sync=true",
        json={
            "event_id": "evt-report-pii-1",
            "call_id": "call-report-pii-1",
            "tenant_id": "tenant-acme",
            "agent_id": "vg-fincare-01",
            "speaker": "user",
            "text": "My private email is raw.secret99@example.test and Aadhaar 4567 8912 3456.",
            "timestamp": "2026-12-05T10:00:00Z",
        },
        headers=headers,
    )

    csv_resp = client.get("/api/v1/reports/export?format=csv", headers=headers)
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "raw.secret99@example.test" not in csv_resp.text
    assert "4567 8912 3456" not in csv_resp.text
    assert "call-report-pii-1" in csv_resp.text

    pdf_resp = client.get("/api/v1/reports/export?format=pdf", headers=headers)
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.headers["content-type"]
    assert pdf_resp.content.startswith(b"%PDF")
