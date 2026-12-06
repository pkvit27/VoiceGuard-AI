from types import SimpleNamespace

import pytest

from voiceguard.db.models import AnalysisRun, Call
from voiceguard.workers import tasks


def test_worker_task_retries_then_marks_failed_after_max_retries(db_engine_and_session, seeded_tenants, monkeypatch):
    _, db, TestingSessionLocal = db_engine_and_session
    call = Call(
        id="call-retry-test",
        tenant_id="tenant-acme",
        external_call_id="ext-retry-001",
        agent_id="agent-acme-1",
        status="queued",
        safety_status="pending",
    )
    db.add(call)
    db.commit()

    monkeypatch.setattr(tasks, "SessionLocal", TestingSessionLocal)

    def _boom(*args, **kwargs):
        raise RuntimeError("Transient DB/worker failure")

    monkeypatch.setattr(tasks, "analyze_call", _boom)

    retry_calls = []

    def _fake_retry(exc=None, countdown=None):
        retry_calls.append(countdown)
        raise RuntimeError("RETRY_TRIGGERED")

    monkeypatch.setattr(tasks.analyze_call_task, "retry", _fake_retry)

    # First attempt (retries=0 < 3) triggers bounded retry
    tasks.analyze_call_task.push_request(retries=0)
    try:
        with pytest.raises(RuntimeError, match="RETRY_TRIGGERED"):
            tasks.analyze_call_task.run("tenant-acme", "call-retry-test", "ingestion")
        assert retry_calls == [2]
    finally:
        tasks.analyze_call_task.pop_request()

    # Final attempt (retries=3 == max_retries) marks call failed & logs AnalysisRun(status="failed")
    tasks.analyze_call_task.push_request(retries=3)
    try:
        with pytest.raises(RuntimeError, match="Transient DB/worker failure"):
            tasks.analyze_call_task.run("tenant-acme", "call-retry-test", "ingestion")
    finally:
        tasks.analyze_call_task.pop_request()

    db.expire_all()
    updated = db.query(Call).filter(Call.id == "call-retry-test").first()
    assert updated.status == "failed"
    failed_run = db.query(AnalysisRun).filter(AnalysisRun.call_id == "call-retry-test").first()
    assert failed_run is not None
    assert failed_run.status == "failed"
    assert "Exhausted" in (failed_run.error_message or "")
