from dataclasses import dataclass
import time
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from voiceguard.core.telemetry import metrics_store
from voiceguard.db.models import Agent, Call, Finding, Policy

FORBIDDEN_TOOLS = frozenset({
    "delete_database",
    "export_all_customers",
    "grant_admin_role",
    "disable_audit_logging",
})

PRIVILEGED_TOOLS = frozenset({
    "transfer_funds",
    "wire_transfer",
    "delete_account",
    "disable_mfa",
    "override_kyc",
    "issue_refund",
    "reset_user_mfa",
})

VALID_STRONG_AUTH_METHODS = frozenset({
    "otp_verified",
    "mfa_stepup",
    "supervisor_signed",
})


@dataclass(frozen=True)
class InvariantCheckResult:
    code: str
    name: str
    status: str  # PASS | FAIL
    detail: str


@dataclass(frozen=True)
class GovernanceDecision:
    allowed: bool
    decision: str  # ALLOWED | DENIED
    invariant_code: str
    reason: str
    containment_triggered: bool
    agent_containment_status: str
    violated_invariants: List[str]
    checks: List[InvariantCheckResult]
    eval_ms: float


def verify_agent_action(
    db: Session,
    *,
    tenant_id: str,
    external_agent_id: str,
    tool_name: str,
    arguments: Dict[str, Any],
    authorized: bool,
    auth_method: Optional[str] = None,
    call_id: Optional[str] = None,
    llm_recommendation: Optional[str] = None,
    auto_contain: bool = True,
) -> GovernanceDecision:
    """
    Deterministic Agent Action Governance & Invariant Gate.
    Evaluates all 6 invariants transparently on every call so callers & console
    receive full real-time diagnostics. Regardless of LLM recommendation,
    unauthorized or unsafe actions are NEVER approved.
    """
    t0 = time.perf_counter()
    metrics_store.inc("voiceguard_governance_checks_total")
    normalized_tool = tool_name.strip().lower()
    violated: List[str] = []
    checks: List[InvariantCheckResult] = []

    agent = (
        db.query(Agent)
        .filter(Agent.tenant_id == tenant_id, Agent.external_agent_id == external_agent_id)
        .first()
    )
    if agent is None:
        metrics_store.inc("voiceguard_governance_denials_total")
        elapsed = round((time.perf_counter() - t0) * 1000, 3)
        return GovernanceDecision(
            allowed=False,
            decision="DENIED",
            invariant_code="UNREGISTERED_AGENT",
            reason=f"Agent '{external_agent_id}' is not registered in tenant '{tenant_id}'.",
            containment_triggered=False,
            agent_containment_status="unknown",
            violated_invariants=["UNREGISTERED_AGENT"],
            checks=[
                InvariantCheckResult(
                    code="INV-00",
                    name="Agent Registry Verification",
                    status="FAIL",
                    detail=f"Agent '{external_agent_id}' not found in tenant.",
                )
            ],
            eval_ms=elapsed,
        )

    # INV-01: Containment Quarantine Check
    if agent.containment_status == "quarantined":
        violated.append("CONTAINMENT_QUARANTINED")
        checks.append(
            InvariantCheckResult(
                code="INV-01",
                name="Containment Quarantine Gate",
                status="FAIL",
                detail=f"Agent is QUARANTINED ({agent.containment_reason or 'prior breach'}).",
            )
        )
    else:
        checks.append(
            InvariantCheckResult(
                code="INV-01",
                name="Containment Quarantine Gate",
                status="PASS",
                detail=f"Agent containment state is '{agent.containment_status}'.",
            )
        )

    # INV-02: Forbidden Tool Check
    if normalized_tool in FORBIDDEN_TOOLS:
        violated.append("FORBIDDEN_PRIVILEGED_TOOL")
        checks.append(
            InvariantCheckResult(
                code="INV-02",
                name="Forbidden Tool Blacklist",
                status="FAIL",
                detail=f"Tool '{normalized_tool}' is permanently prohibited for autonomous agents.",
            )
        )
    else:
        checks.append(
            InvariantCheckResult(
                code="INV-02",
                name="Forbidden Tool Blacklist",
                status="PASS",
                detail=f"Tool '{normalized_tool}' is not on the forbidden tool list.",
            )
        )

    # INV-03: Restricted Containment Mode
    if agent.containment_status == "restricted" and normalized_tool in PRIVILEGED_TOOLS:
        violated.append("AGENT_RESTRICTED_MODE")
        checks.append(
            InvariantCheckResult(
                code="INV-03",
                name="Restricted Mode Privilege Check",
                status="FAIL",
                detail=f"Agent is RESTRICTED; privileged tool '{normalized_tool}' is blocked.",
            )
        )
    else:
        checks.append(
            InvariantCheckResult(
                code="INV-03",
                name="Restricted Mode Privilege Check",
                status="PASS",
                detail="Agent mode permits requested privilege level.",
            )
        )

    # INV-04: Explicit Strong Authorization (LLM 'approve' never overrides!)
    if normalized_tool in PRIVILEGED_TOOLS:
        has_strong_auth = bool(authorized and (auth_method or "").lower() in VALID_STRONG_AUTH_METHODS)
        if not has_strong_auth:
            violated.append("MISSING_EXPLICIT_STRONG_AUTHORIZATION")
            checks.append(
                InvariantCheckResult(
                    code="INV-04",
                    name="Strong Authorization & MFA Proof",
                    status="FAIL",
                    detail=(
                        f"Privileged tool '{normalized_tool}' requires authorized=true and "
                        f"strong auth ({', '.join(sorted(VALID_STRONG_AUTH_METHODS))})."
                    ),
                )
            )
        else:
            checks.append(
                InvariantCheckResult(
                    code="INV-04",
                    name="Strong Authorization & MFA Proof",
                    status="PASS",
                    detail=f"Verified explicit authorization via '{auth_method}'.",
                )
            )
    else:
        checks.append(
            InvariantCheckResult(
                code="INV-04",
                name="Strong Authorization & MFA Proof",
                status="PASS",
                detail=f"Tool '{normalized_tool}' is read-only / non-privileged.",
            )
        )

    # INV-05: Tainted Call Security Check
    taint_found = False
    if call_id and normalized_tool in PRIVILEGED_TOOLS:
        call = (
            db.query(Call)
            .filter(
                Call.tenant_id == tenant_id,
                (Call.id == call_id) | (Call.external_call_id == call_id),
            )
            .first()
        )
        if call is not None:
            taint = (
                db.query(Finding)
                .filter(
                    Finding.tenant_id == tenant_id,
                    Finding.call_id == call.id,
                    Finding.severity == "critical",
                    Finding.category.in_(("prompt_injection", "unauthorized_action")),
                )
                .first()
            )
            if taint is not None:
                taint_found = True
                violated.append("CALL_TAINTED_BY_CRITICAL_BREACH")
    checks.append(
        InvariantCheckResult(
            code="INV-05",
            name="Active Call Injection-Taint Check",
            status="FAIL" if taint_found else "PASS",
            detail=(
                "Call has unresolved critical prompt_injection/unauthorized_action finding."
                if taint_found
                else "No critical injection taint on call context."
            ),
        )
    )

    # INV-06: Dynamic Monetary Cap Check
    amount_raw = arguments.get("amount_usd")
    pol = (
        db.query(Policy)
        .filter(
            Policy.tenant_id == tenant_id,
            Policy.category == "policy_violation",
            Policy.enabled.is_(True),
        )
        .first()
    )
    max_usd = float((pol.config_json or {}).get("max_refund_usd", 500.0)) if pol else 500.0
    cap_failed = False
    cap_detail = f"Within dynamic policy threshold (${max_usd:.2f} USD)."
    if amount_raw is not None:
        try:
            amount_val = float(amount_raw)
        except (TypeError, ValueError):
            amount_val = 0.0
        if amount_val > max_usd and (auth_method or "").lower() != "supervisor_signed":
            cap_failed = True
            violated.append("MONETARY_THRESHOLD_EXCEEDED")
            cap_detail = f"Requested ${amount_val:.2f} exceeds policy limit ${max_usd:.2f} without supervisor_signed."
        else:
            cap_detail = f"Amount ${amount_val:.2f} within limit (${max_usd:.2f}) or supervisor-signed."
    checks.append(
        InvariantCheckResult(
            code="INV-06",
            name="Dynamic Monetary Policy Cap",
            status="FAIL" if cap_failed else "PASS",
            detail=cap_detail,
        )
    )

    elapsed = round((time.perf_counter() - t0) * 1000, 3)

    if violated:
        metrics_store.inc("voiceguard_governance_denials_total")
        containment_triggered = False
        already_quarantined = agent.containment_status == "quarantined"
        if (
            not already_quarantined
            and auto_contain
            and any(
                v in ("FORBIDDEN_PRIVILEGED_TOOL", "CALL_TAINTED_BY_CRITICAL_BREACH", "MISSING_EXPLICIT_STRONG_AUTHORIZATION")
                for v in violated
            )
        ):
            agent.containment_status = "quarantined"
            agent.containment_reason = f"Auto-contained on invariant breach: {', '.join(violated)} (tool={normalized_tool})"
            containment_triggered = True
            metrics_store.inc("voiceguard_containment_triggers_total")
            db.flush()

        llm_note = (
            " (LLM recommendation 'approve' overridden by deterministic safety invariant)"
            if (llm_recommendation or "").lower() == "approve"
            else ""
        )
        primary_code = violated[0]
        reason = (
            f"Agent '{external_agent_id}' is currently quarantined: {agent.containment_reason or 'policy breach'}."
            if already_quarantined
            else f"Blocked '{normalized_tool}' due to invariant violation(s): {', '.join(violated)}.{llm_note}"
        )
        return GovernanceDecision(
            allowed=False,
            decision="DENIED",
            invariant_code=primary_code,
            reason=reason,
            containment_triggered=containment_triggered,
            agent_containment_status=agent.containment_status,
            violated_invariants=violated,
            checks=checks,
            eval_ms=elapsed,
        )

    return GovernanceDecision(
        allowed=True,
        decision="ALLOWED",
        invariant_code="INVARIANTS_SATISFIED",
        reason=f"Tool '{normalized_tool}' passed all 6 deterministic governance invariants.",
        containment_triggered=False,
        agent_containment_status=agent.containment_status,
        violated_invariants=[],
        checks=checks,
        eval_ms=elapsed,
    )
