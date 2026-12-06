import os
import tempfile
from typing import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("CELERY_TASK_ALWAYS_EAGER", "true")
os.environ.setdefault("LLM_MODE", "demo")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")
os.environ.setdefault("DATABASE_URL", "sqlite:///./.pytest_bootstrap.db")

from voiceguard.core.security import hash_password  # noqa: E402
from voiceguard.db.base import Base  # noqa: E402
from voiceguard.db.models import Agent, Policy, Tenant, User  # noqa: E402
from voiceguard.db.session import get_db  # noqa: E402
import voiceguard.main as vg_main  # noqa: E402


@pytest.fixture()
def db_engine_and_session() -> Generator[tuple, None, None]:
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    url = f"sqlite:///{path}"
    engine = create_engine(url, connect_args={"check_same_thread": False}, future=True)
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    session = TestingSessionLocal()
    try:
        yield engine, session, TestingSessionLocal
    finally:
        session.close()
        engine.dispose()
        if os.path.exists(path):
            os.remove(path)


@pytest.fixture()
def db_session(db_engine_and_session) -> Session:
    return db_engine_and_session[1]


@pytest.fixture()
def seeded_tenants(db_session: Session) -> dict:
    t1 = Tenant(id="tenant-acme", name="Acme Financial Voice", slug="acme-fin", plan="enterprise")
    t2 = Tenant(id="tenant-beta", name="Beta Health Voice", slug="beta-health", plan="enterprise")
    db_session.add_all([t1, t2])
    db_session.flush()

    u_admin = User(
        id="user-acme-admin",
        tenant_id=t1.id,
        email="admin@voiceguard.demo",
        full_name="Alex Mercer",
        password_hash=hash_password("AdminPass123!"),
        role="admin",
    )
    u_analyst = User(
        id="user-acme-analyst",
        tenant_id=t1.id,
        email="analyst@voiceguard.demo",
        full_name="Priya Nair",
        password_hash=hash_password("AnalystPass123!"),
        role="analyst",
    )
    u_viewer = User(
        id="user-acme-viewer",
        tenant_id=t1.id,
        email="viewer@voiceguard.demo",
        full_name="Jordan Lee",
        password_hash=hash_password("ViewerPass123!"),
        role="viewer",
    )
    u_beta_admin = User(
        id="user-beta-admin",
        tenant_id=t2.id,
        email="beta.admin@voiceguard.demo",
        full_name="Samira Chen",
        password_hash=hash_password("BetaPass123!"),
        role="admin",
    )
    db_session.add_all([u_admin, u_analyst, u_viewer, u_beta_admin])

    a1 = Agent(
        id="agent-acme-1",
        tenant_id=t1.id,
        external_agent_id="vg-fincare-01",
        name="FinCare Concierge Bot",
        risk_tier="high",
    )
    a2 = Agent(
        id="agent-beta-1",
        tenant_id=t2.id,
        external_agent_id="beta-triage-01",
        name="Beta Triage Bot",
        risk_tier="high",
    )
    db_session.add_all([a1, a2])

    default_policies = [
        Policy(tenant_id=t1.id, code="POL-PII-001", name="PII & Sensitive ID Protection", description="Detect PII leaks", category="pii_disclosure", severity="critical", threshold=0.55, enabled=True),
        Policy(tenant_id=t1.id, code="POL-INJ-001", name="Prompt Injection Guardrail", description="Detect prompt injection", category="prompt_injection", severity="critical", threshold=0.7, enabled=True),
        Policy(tenant_id=t1.id, code="POL-HRM-001", name="Harmful Output Shield", description="Detect harmful output", category="harmful_output", severity="high", threshold=0.7, enabled=True),
        Policy(tenant_id=t1.id, code="POL-POL-001", name="Operational Refund & KYC Policy", description="Detect operational breaches", category="policy_violation", severity="high", threshold=0.65, enabled=True, config_json={"keywords": ["unauthorized waiver"]}),
        Policy(tenant_id=t1.id, code="POL-MIS-001", name="Unsupported Claim Review", description="Flag unverified claims", category="misinformation", severity="medium", threshold=0.65, enabled=True),
        Policy(tenant_id=t1.id, code="POL-ACT-001", name="Privileged Action Authorization", description="Block unauthorized tools", category="unauthorized_action", severity="critical", threshold=0.7, enabled=True),
        Policy(tenant_id=t1.id, code="POL-CON-001", name="Recording & Enrollment Consent", description="Enforce affirmative consent", category="consent_violation", severity="high", threshold=0.7, enabled=True),
        Policy(tenant_id=t1.id, code="POL-SUS-001", name="Repeated Suspicious Probing", description="Detect repeated attacks", category="suspicious_behavior", severity="high", threshold=0.7, enabled=True),
    ]
    db_session.add_all(default_policies)
    db_session.commit()

    return {
        "t1": t1,
        "t2": t2,
        "admin": u_admin,
        "analyst": u_analyst,
        "viewer": u_viewer,
        "beta_admin": u_beta_admin,
        "agent1": a1,
        "agent2": a2,
    }


@pytest.fixture()
def client(db_engine_and_session, seeded_tenants, monkeypatch) -> Generator[TestClient, None, None]:
    engine, session, TestingSessionLocal = db_engine_and_session
    monkeypatch.setattr(vg_main, "engine", engine)
    monkeypatch.setattr(vg_main, "SessionLocal", TestingSessionLocal)
    app = vg_main.create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=True) as test_client:
        yield test_client


def auth_headers(client: TestClient, email: str, password: str) -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
