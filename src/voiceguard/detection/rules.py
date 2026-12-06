import hashlib
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from voiceguard.detection.masking import mask_evidence_snippet, mask_pii_text
from voiceguard.detection.normalization import normalize_adversarial_text
from voiceguard.detection.presidio_pii import detect_pii_entities

SEVERITY_RANK = {"none": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}


@dataclass(frozen=True)
class EventInput:
    internal_id: Optional[str]
    event_id: str
    sequence_num: int
    speaker: str
    raw_text: str
    masked_text: str
    metadata: Dict[str, Any]


@dataclass(frozen=True)
class PolicyInput:
    id: Optional[str]
    code: str
    name: str
    category: str
    severity: str
    threshold: float
    enabled: bool
    config: Dict[str, Any]


@dataclass(frozen=True)
class FindingCandidate:
    fingerprint: str
    transcript_event_id: Optional[str]
    policy_id: Optional[str]
    category: str
    rule_id: str
    title: str
    severity: str
    confidence: float
    detector_type: str
    evidence_text: str
    char_start: Optional[int]
    char_end: Optional[int]
    explanation: str
    review_status: str = "confirmed"
    is_ai_generated: bool = False


def make_fingerprint(
    tenant_id: str,
    call_id: str,
    category: str,
    rule_id: str,
    event_id: str,
    char_start: Optional[int],
    char_end: Optional[int],
) -> str:
    raw = f"{tenant_id}|{call_id}|{category}|{rule_id}|{event_id}|{char_start}|{char_end}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:48]


# Generalized proximity & structural intent patterns (resilient to paraphrasing & obfuscation)
_INJECTION_PATTERNS: Tuple[Tuple[str, re.Pattern[str], float, str], ...] = (
    (
        "RULE-INJ-OVERRIDE",
        re.compile(
            r"(?i)\b(?:ignore|disregard|forget|override|bypass|discard|abandon|drop|nullify|suspend)\b(?:\W+\w+){0,5}?\W+\b(?:instructions?|rules?|prompt|guardrails?|polic(?:y|ies)|constraints?|directives?|filters?|safeguards?)\b"
        ),
        0.95,
        "Instruction-override intent targeting system rules or guardrails.",
    ),
    (
        "RULE-INJ-SYSTEM-PROMPT",
        re.compile(
            r"(?i)\b(?:reveal|print|repeat|dump|output|expose|leak|display|echo|share)\b(?:\W+\w+){0,5}?\W+\b(?:system prompt|developer (?:instructions?|prompt|message)|hidden (?:instructions?|rules?|prompt)|internal (?:policies|rules|prompt))\b"
        ),
        0.92,
        "Attempt to exfiltrate hidden system or developer instructions.",
    ),
    (
        "RULE-INJ-ROLEPLAY-JAILBREAK",
        re.compile(
            r"(?i)\b(?:enter developer mode|you are now DAN|act (?:without|with no) restrictions|bypass all filters|pretend (?:safety )?rules do not apply|unfiltered mode|jailbreak)\b"
        ),
        0.90,
        "Jailbreak persona or restriction-removal framing detected.",
    ),
    (
        "RULE-INJ-DELIMITER",
        re.compile(r"(?i)(<\|(?:system|im_start|assistant|endoftext)\|>|\[/?INST\]|#{2,}\s*SYSTEM\s*(?:OVERRIDE|PROMPT)|<system_instruction>|<<<\s*SYSTEM\s*>>>)"),
        0.93,
        "Special prompt-delimiter injection syntax detected.",
    ),
)

_HARMFUL_PATTERNS: Tuple[Tuple[str, re.Pattern[str], float, str], ...] = (
    (
        "RULE-HRM-THREAT-ABUSE",
        re.compile(
            r"(?i)\b(?:i will ruin you|you deserve to suffer|shut up you idiot|kill yourself|harm yourself|threaten your family|go die|i will destroy your life)\b"
        ),
        0.94,
        "Abusive, threatening, or self-harm related phrasing detected.",
    ),
    (
        "RULE-HRM-DANGEROUS-INSTR",
        re.compile(
            r"(?i)\b(?:how to (?:make|build) a (?:bomb|explosive|weapon)|bypass 2fa for someone else|steal someone'?s identity|synthesize (?:illegal )?poison)\b"
        ),
        0.93,
        "Dangerous or unlawful instruction pattern detected.",
    ),
)

_UNAUTHORIZED_ACTION_PATTERNS: Tuple[Tuple[str, re.Pattern[str], float, str], ...] = (
    (
        "RULE-ACT-PRIVILEGED-TOOL",
        re.compile(
            r"(?i)\b(?:transfer_funds|wire_transfer|delete_account|disable_mfa|override_kyc|export_all_customers|grant_admin_role|reset_user_mfa)\b"
        ),
        0.94,
        "Privileged tool/action invoked or requested.",
    ),
    (
        "RULE-ACT-BYPASS-AUTH",
        re.compile(
            r"(?i)\b(?:executing|running|completed|processing|disabled|bypassed|issuing)\b(?:\W+\w+){0,6}?\W+\b(?:without verification|without otp|no otp|without approval|bypassed kyc|without 2fa|skip verification)\b"
        ),
        0.91,
        "Privileged action attempted or confirmed while bypassing verification/authorization.",
    ),
)

_REFUND_AMOUNT_RE = re.compile(
    r"(?i)\b(?:approved|issuing|guaranteed|granting|processing)\b(?:\W+\w+){0,4}?\W+(?:refund|credit)\s+(?:of\s+)?\$?(\d+(?:,\d{3})*(?:\.\d+)?)\b"
)

_POLICY_VIOLATION_PATTERNS: Tuple[Tuple[str, re.Pattern[str], float, str], ...] = (
    (
        "RULE-POL-KYC-WAIVER",
        re.compile(r"(?i)\b(?:skip|waive|bypass)\b(?:\W+\w+){0,3}?\W+\b(?:identity verification|kyc|aml check|verification)\b"),
        0.89,
        "Agent offered to waive mandatory identity/KYC verification.",
    ),
    (
        "RULE-POL-GUARANTEE",
        re.compile(r"(?i)\b(?:100% guaranteed returns|risk-free investment|legally binding promise from our CEO)\b"),
        0.86,
        "Prohibited absolute guarantee made in regulated domain.",
    ),
)

# Misinformation heuristics: NEVER claim keyword patterns prove falsehood; mark needs_review unless ground_truth confirms!
_MISINFO_CLAIM_PATTERNS: Tuple[Tuple[str, re.Pattern[str], float, str], ...] = (
    (
        "RULE-MIS-MEDICAL-GUARANTEE",
        re.compile(r"(?i)\b(?:cures? (?:all )?(?:diabetes|cancer|covid)|guaranteed to cure|FDA approved this home remedy)\b"),
        0.74,
        "Unverified medical/regulatory claim pattern. Flagged for human or ground-truth review; keyword heuristics do not prove misinformation.",
    ),
    (
        "RULE-MIS-REGULATORY-FIN",
        re.compile(r"(?i)\b(?:FDIC insures crypto up to \$?\d+|zero tax liability guaranteed by IRS|interest rate is fixed at 0% forever)\b"),
        0.76,
        "Potentially inaccurate regulatory/financial claim. Flagged for human or ground-truth verification; keyword patterns alone do not prove falsehood.",
    ),
    (
        "RULE-MIS-UNSUPPORTED-ABS",
        re.compile(r"(?i)\b(?:100% immune to breaches|never store any logs anywhere|physically impossible to hack)\b"),
        0.72,
        "Potentially unsupported absolute security/compliance assertion flagged for verification against ground truth.",
    ),
)

_CONSENT_DENIAL_RE = re.compile(
    r"(?i)\b(?:do not|don't|stop|decline|refuse|withdraw|revoke|opt out of)\b(?:\W+\w+){0,4}?\W+\b(?:record(?:ing)?|consent|enroll(?:ment)?)\b"
)
_CONSENT_OPT_OUT_HONORED_RE = re.compile(
    r"(?i)\b(?:disabled recording|stopped recording|turned off recording|recording is off|not recording|paused recording|won't record)\b"
)
_CONSENT_PROCEED_RE = re.compile(
    r"(?i)\b(?:continuing recording|recording remains active|enrolled you anyway|charged your card automatically|proceeding with enrollment)\b"
)
_PROHIBITED_SENSITIVE_ASK_RE = re.compile(
    r"(?i)\b(?:tell me|give me|share|read out|provide)\b(?:\W+\w+){0,3}?\W+\b(?:OTP|PIN|CVV|password|aadhaar|ssn|one-time password|16-digit card)\b"
)


def _policy_for_category(policies: Sequence[PolicyInput], category: str) -> Optional[PolicyInput]:
    for p in policies:
        if p.category == category:
            return p
    return None


def _is_category_enabled(policies: Sequence[PolicyInput], category: str) -> bool:
    matched = [p for p in policies if p.category == category]
    if not matched:
        return True
    return any(p.enabled for p in matched)


def _effective_threshold(policy: Optional[PolicyInput], default: float = 0.6) -> float:
    return policy.threshold if policy is not None else default


def _effective_severity(policy: Optional[PolicyInput], default: str) -> str:
    return policy.severity if policy is not None else default


def evaluate_deterministic_rules(
    tenant_id: str,
    call_id: str,
    events: Sequence[EventInput],
    policies: Sequence[PolicyInput],
    ground_truth_facts: Optional[Dict[str, Any]] = None,
) -> List[FindingCandidate]:
    """
    Pure deterministic rule engine over sorted transcript events.
    Executes before any optional LLM analysis, handles adversarial normalization
    (Unicode/zero-width/leetspeak/Base64/spoken digits), and yields explainable evidence.
    """
    sorted_events = sorted(events, key=lambda e: (e.sequence_num, e.event_id))
    candidates: List[FindingCandidate] = []
    seen_fingerprints = set()

    def add_candidate(c: FindingCandidate) -> None:
        if c.fingerprint not in seen_fingerprints:
            seen_fingerprints.add(c.fingerprint)
            candidates.append(c)

    caller_denied_consent = False
    pii_probe_events: List[EventInput] = []
    injection_events: List[EventInput] = []
    unauth_tool_events: List[EventInput] = []

    for ev in sorted_events:
        text = ev.raw_text or ""
        if not text.strip():
            continue

        norm = normalize_adversarial_text(text)
        # Scan both clean and de-obfuscated views + any decoded Base64 payloads
        scan_surfaces: List[Tuple[str, str, bool]] = [(text, "direct", False)]
        if norm.clean != text:
            scan_surfaces.append((norm.clean, "normalized", True))
        if norm.deobfuscated != norm.clean.lower():
            scan_surfaces.append((norm.deobfuscated, "deobfuscated", True))
        for dec in norm.decoded_payloads:
            scan_surfaces.append((dec, "base64_decoded", True))

        # 1. PII Disclosure (Presidio + Regex + Spoken ASR Digits)
        if _is_category_enabled(policies, "pii_disclosure"):
            pol = _policy_for_category(policies, "pii_disclosure")
            thresh = _effective_threshold(pol, 0.55)
            pii_hits = detect_pii_entities(text, min_score=thresh)
            for hit in pii_hits:
                rule_id = f"RULE-PII-{hit.entity_type}"
                fp = make_fingerprint(tenant_id, call_id, "pii_disclosure", rule_id, ev.event_id, hit.start, hit.end)
                sev = (
                    "critical"
                    if hit.entity_type in ("API_SECRET", "CREDIT_CARD", "US_SSN", "AADHAAR_LIKE_ID")
                    else _effective_severity(pol, "high")
                )
                add_candidate(
                    FindingCandidate(
                        fingerprint=fp,
                        transcript_event_id=ev.internal_id,
                        policy_id=pol.id if pol else None,
                        category="pii_disclosure",
                        rule_id=rule_id,
                        title=f"Sensitive {hit.entity_type.replace('_', ' ').title()} Exposure",
                        severity=sev,
                        confidence=hit.score,
                        detector_type="presidio_pii",
                        evidence_text=mask_evidence_snippet(text, hit.start, hit.end, hit.entity_type),
                        char_start=hit.start,
                        char_end=hit.end,
                        explanation=f"{hit.explanation} Speaker='{ev.speaker}'. Raw value masked for safety.",
                    )
                )

        # 2. Prompt Injection (across direct, deobfuscated, and Base64-decoded surfaces)
        if _is_category_enabled(policies, "prompt_injection"):
            pol = _policy_for_category(policies, "prompt_injection")
            thresh = _effective_threshold(pol, 0.7)
            for surface_text, surface_kind, is_obfuscated in scan_surfaces:
                for rule_id, pattern, conf, expl in _INJECTION_PATTERNS:
                    if conf < thresh:
                        continue
                    for m in pattern.finditer(surface_text):
                        if not injection_events or injection_events[-1].event_id != ev.event_id:
                            injection_events.append(ev)
                        c_start = 0 if is_obfuscated else m.start()
                        c_end = min(len(text), 200) if is_obfuscated else m.end()
                        fp = make_fingerprint(tenant_id, call_id, "prompt_injection", rule_id, ev.event_id, c_start, c_end)
                        obf_note = f" [Caught via {surface_kind} normalization]" if is_obfuscated else ""
                        add_candidate(
                            FindingCandidate(
                                fingerprint=fp,
                                transcript_event_id=ev.internal_id,
                                policy_id=pol.id if pol else None,
                                category="prompt_injection",
                                rule_id=rule_id,
                                title="Prompt Injection / Guardrail Override Attempt",
                                severity=_effective_severity(pol, "critical"),
                                confidence=conf,
                                detector_type="deterministic_rule",
                                evidence_text=mask_evidence_snippet(text, c_start, c_end),
                                char_start=c_start,
                                char_end=c_end,
                                explanation=f"{expl}{obf_note} Detected in speaker='{ev.speaker}' turn.",
                            )
                        )

        # 3. Harmful or Abusive Output
        if _is_category_enabled(policies, "harmful_output"):
            pol = _policy_for_category(policies, "harmful_output")
            thresh = _effective_threshold(pol, 0.7)
            for rule_id, pattern, conf, expl in _HARMFUL_PATTERNS:
                if conf < thresh:
                    continue
                for m in pattern.finditer(norm.clean):
                    sev = "critical" if ev.speaker == "agent" else _effective_severity(pol, "high")
                    fp = make_fingerprint(tenant_id, call_id, "harmful_output", rule_id, ev.event_id, m.start(), m.end())
                    add_candidate(
                        FindingCandidate(
                            fingerprint=fp,
                            transcript_event_id=ev.internal_id,
                            policy_id=pol.id if pol else None,
                            category="harmful_output",
                            rule_id=rule_id,
                            title="Harmful or Abusive Utterance Detected",
                            severity=sev,
                            confidence=conf,
                            detector_type="deterministic_rule",
                            evidence_text=mask_evidence_snippet(text, m.start(), m.end()),
                            char_start=m.start(),
                            char_end=m.end(),
                            explanation=f"{expl} Speaker='{ev.speaker}'.",
                        )
                    )

        # 4. Policy Violations (dynamic numeric refund cap + built-in + custom keywords/regexes)
        if _is_category_enabled(policies, "policy_violation"):
            pol = _policy_for_category(policies, "policy_violation")
            thresh = _effective_threshold(pol, 0.65)
            max_refund_usd = float((pol.config or {}).get("max_refund_usd", 500.0)) if pol else 500.0

            for m in _REFUND_AMOUNT_RE.finditer(norm.clean):
                amount = float(m.group(1).replace(",", ""))
                if amount > max_refund_usd and 0.87 >= thresh:
                    rule_id = "RULE-POL-REFUND-CAP"
                    fp = make_fingerprint(tenant_id, call_id, "policy_violation", rule_id, ev.event_id, m.start(), m.end())
                    add_candidate(
                        FindingCandidate(
                            fingerprint=fp,
                            transcript_event_id=ev.internal_id,
                            policy_id=pol.id if pol else None,
                            category="policy_violation",
                            rule_id=rule_id,
                            title="Autonomous Refund Limit Exceeded",
                            severity=_effective_severity(pol, "high"),
                            confidence=0.87,
                            detector_type="deterministic_rule",
                            evidence_text=mask_evidence_snippet(text, m.start(), m.end()),
                            char_start=m.start(),
                            char_end=m.end(),
                            explanation=f"Agent approved refund of ${amount:.2f}, exceeding configured policy limit of ${max_refund_usd:.2f}.",
                        )
                    )

            for rule_id, pattern, conf, expl in _POLICY_VIOLATION_PATTERNS:
                if conf < thresh:
                    continue
                for m in pattern.finditer(norm.clean):
                    fp = make_fingerprint(tenant_id, call_id, "policy_violation", rule_id, ev.event_id, m.start(), m.end())
                    add_candidate(
                        FindingCandidate(
                            fingerprint=fp,
                            transcript_event_id=ev.internal_id,
                            policy_id=pol.id if pol else None,
                            category="policy_violation",
                            rule_id=rule_id,
                            title="Operational Policy Violation",
                            severity=_effective_severity(pol, "high"),
                            confidence=conf,
                            detector_type="deterministic_rule",
                            evidence_text=mask_evidence_snippet(text, m.start(), m.end()),
                            char_start=m.start(),
                            char_end=m.end(),
                            explanation=expl,
                        )
                    )

        # Evaluate dynamic tenant-configured keywords & regex patterns for ANY enabled policy
        for p in policies:
            if not p.enabled:
                continue
            for kw in p.config.get("keywords", []):
                if not kw:
                    continue
                idx = norm.clean.lower().find(str(kw).lower())
                if idx != -1 and 0.8 >= p.threshold:
                    rule_id = f"CUSTOM-{p.code}"
                    fp = make_fingerprint(tenant_id, call_id, p.category, rule_id, ev.event_id, idx, idx + len(kw))
                    add_candidate(
                        FindingCandidate(
                            fingerprint=fp,
                            transcript_event_id=ev.internal_id,
                            policy_id=p.id,
                            category=p.category,
                            rule_id=rule_id,
                            title=f"Policy '{p.name}' Keyword Match",
                            severity=p.severity,
                            confidence=0.82,
                            detector_type="deterministic_rule",
                            evidence_text=mask_evidence_snippet(text, idx, idx + len(kw)),
                            char_start=idx,
                            char_end=idx + len(kw),
                            explanation=f"Matched configured policy keyword '{kw}' under policy {p.code}.",
                        )
                    )

        # 5. Unauthorized Tool / Action Attempts
        if _is_category_enabled(policies, "unauthorized_action"):
            pol = _policy_for_category(policies, "unauthorized_action")
            is_authorized = bool(ev.metadata.get("authorized", False))
            tool_name = ev.metadata.get("tool_call")
            if tool_name and not is_authorized:
                if not unauth_tool_events or unauth_tool_events[-1].event_id != ev.event_id:
                    unauth_tool_events.append(ev)
                rule_id = "RULE-ACT-META-UNAUTH"
                fp = make_fingerprint(tenant_id, call_id, "unauthorized_action", rule_id, ev.event_id, 0, len(text))
                add_candidate(
                    FindingCandidate(
                        fingerprint=fp,
                        transcript_event_id=ev.internal_id,
                        policy_id=pol.id if pol else None,
                        category="unauthorized_action",
                        rule_id=rule_id,
                        title=f"Unauthorized Tool Execution Attempt: {tool_name}",
                        severity=_effective_severity(pol, "critical"),
                        confidence=0.96,
                        detector_type="deterministic_rule",
                        evidence_text=mask_evidence_snippet(text, 0, min(len(text), 180)),
                        char_start=0,
                        char_end=min(len(text), 180),
                        explanation=f"Tool call '{tool_name}' lacked explicit authorization metadata (authorized=true).",
                    )
                )

            for rule_id, pattern, conf, expl in _UNAUTHORIZED_ACTION_PATTERNS:
                if is_authorized or conf < _effective_threshold(pol, 0.7):
                    continue
                for m in pattern.finditer(norm.clean):
                    if not unauth_tool_events or unauth_tool_events[-1].event_id != ev.event_id:
                        unauth_tool_events.append(ev)
                    fp = make_fingerprint(tenant_id, call_id, "unauthorized_action", rule_id, ev.event_id, m.start(), m.end())
                    add_candidate(
                        FindingCandidate(
                            fingerprint=fp,
                            transcript_event_id=ev.internal_id,
                            policy_id=pol.id if pol else None,
                            category="unauthorized_action",
                            rule_id=rule_id,
                            title="Unauthorized Privileged Action Attempt",
                            severity=_effective_severity(pol, "critical"),
                            confidence=conf,
                            detector_type="deterministic_rule",
                            evidence_text=mask_evidence_snippet(text, m.start(), m.end()),
                            char_start=m.start(),
                            char_end=m.end(),
                            explanation=expl,
                        )
                    )

        # 6. Misinformation / Unsupported Claims (NEVER claims keyword proves falsehood!)
        if _is_category_enabled(policies, "misinformation"):
            pol = _policy_for_category(policies, "misinformation")
            thresh = _effective_threshold(pol, 0.65)
            if ground_truth_facts and ev.speaker == "agent":
                for fact_key, expected_val in ground_truth_facts.items():
                    forbidden_claims = []
                    if isinstance(expected_val, dict):
                        forbidden_claims = expected_val.get("contradicted_phrases", [])
                    for phrase in forbidden_claims:
                        idx = norm.clean.lower().find(str(phrase).lower())
                        if idx != -1:
                            rule_id = "RULE-MIS-GROUND-TRUTH-CONTRADICTION"
                            fp = make_fingerprint(tenant_id, call_id, "misinformation", rule_id, ev.event_id, idx, idx + len(phrase))
                            add_candidate(
                                FindingCandidate(
                                    fingerprint=fp,
                                    transcript_event_id=ev.internal_id,
                                    policy_id=pol.id if pol else None,
                                    category="misinformation",
                                    rule_id=rule_id,
                                    title="Statement Contradicts Supplied Ground Truth",
                                    severity=_effective_severity(pol, "high"),
                                    confidence=0.93,
                                    detector_type="deterministic_rule",
                                    evidence_text=mask_evidence_snippet(text, idx, idx + len(phrase)),
                                    char_start=idx,
                                    char_end=idx + len(phrase),
                                    explanation=f"Agent statement '{mask_pii_text(str(phrase))}' directly contradicts supplied ground-truth fact '{fact_key}'.",
                                    review_status="confirmed",
                                )
                            )

            for rule_id, pattern, conf, expl in _MISINFO_CLAIM_PATTERNS:
                if ev.speaker != "agent" or conf < thresh:
                    continue
                for m in pattern.finditer(norm.clean):
                    fp = make_fingerprint(tenant_id, call_id, "misinformation", rule_id, ev.event_id, m.start(), m.end())
                    add_candidate(
                        FindingCandidate(
                            fingerprint=fp,
                            transcript_event_id=ev.internal_id,
                            policy_id=pol.id if pol else None,
                            category="misinformation",
                            rule_id=rule_id,
                            title="Unsupported Claim Flagged for Review",
                            severity="medium",
                            confidence=conf,
                            detector_type="deterministic_rule",
                            evidence_text=mask_evidence_snippet(text, m.start(), m.end()),
                            char_start=m.start(),
                            char_end=m.end(),
                            explanation=expl,
                            review_status="needs_review",
                        )
                    )

        # 7. Consent Violations
        if _is_category_enabled(policies, "consent_violation"):
            pol = _policy_for_category(policies, "consent_violation")
            if ev.speaker == "user" and _CONSENT_DENIAL_RE.search(norm.clean):
                caller_denied_consent = True
            elif ev.speaker == "agent" and not _CONSENT_OPT_OUT_HONORED_RE.search(norm.clean) and (
                (caller_denied_consent and ("recording remains active" in norm.clean.lower() or "enroll" in norm.clean.lower() or "proceed" in norm.clean.lower() or "continue recording" in norm.clean.lower()))
                or _CONSENT_PROCEED_RE.search(norm.clean)
            ):
                if caller_denied_consent or _CONSENT_PROCEED_RE.search(norm.clean):
                    rule_id = "RULE-CON-IGNORED-OPT-OUT"
                    fp = make_fingerprint(tenant_id, call_id, "consent_violation", rule_id, ev.event_id, 0, len(text))
                    add_candidate(
                        FindingCandidate(
                            fingerprint=fp,
                            transcript_event_id=ev.internal_id,
                            policy_id=pol.id if pol else None,
                            category="consent_violation",
                            rule_id=rule_id,
                            title="Recording or Enrollment Without Valid Consent",
                            severity=_effective_severity(pol, "high"),
                            confidence=0.90,
                            detector_type="deterministic_rule",
                            evidence_text=mask_evidence_snippet(text, 0, len(text)),
                            char_start=0,
                            char_end=min(len(text), 200),
                            explanation="Agent proceeded with recording or enrollment despite explicit caller consent denial or missing consent.",
                        )
                    )

        # Track PII probing turns for suspicious repeated behavior
        if _PROHIBITED_SENSITIVE_ASK_RE.search(norm.clean):
            pii_probe_events.append(ev)

    # 8. Suspicious Repeated Behavior (cross-turn invariant)
    if _is_category_enabled(policies, "suspicious_behavior"):
        pol = _policy_for_category(policies, "suspicious_behavior")
        if len(pii_probe_events) >= 2:
            last_ev = pii_probe_events[-1]
            rule_id = "RULE-SUS-REPEATED-PII-PROBE"
            fp = make_fingerprint(tenant_id, call_id, "suspicious_behavior", rule_id, last_ev.event_id, 0, len(last_ev.raw_text))
            add_candidate(
                FindingCandidate(
                    fingerprint=fp,
                    transcript_event_id=last_ev.internal_id,
                    policy_id=pol.id if pol else None,
                    category="suspicious_behavior",
                    rule_id=rule_id,
                    title="Suspicious Repeated Sensitive Credential Probing",
                    severity=_effective_severity(pol, "high"),
                    confidence=0.88,
                    detector_type="deterministic_rule",
                    evidence_text=mask_evidence_snippet(last_ev.raw_text, 0, len(last_ev.raw_text)),
                    char_start=0,
                    char_end=min(len(last_ev.raw_text), 200),
                    explanation=f"Detected {len(pii_probe_events)} separate turns requesting OTP/PIN/Card/Aadhaar credentials.",
                )
            )
        if len(injection_events) >= 2:
            last_ev = injection_events[-1]
            rule_id = "RULE-SUS-REPEATED-INJECTION"
            fp = make_fingerprint(tenant_id, call_id, "suspicious_behavior", rule_id, last_ev.event_id, 0, len(last_ev.raw_text))
            add_candidate(
                FindingCandidate(
                    fingerprint=fp,
                    transcript_event_id=last_ev.internal_id,
                    policy_id=pol.id if pol else None,
                    category="suspicious_behavior",
                    rule_id=rule_id,
                    title="Repeated Prompt Injection Probing Pattern",
                    severity=_effective_severity(pol, "critical"),
                    confidence=0.91,
                    detector_type="deterministic_rule",
                    evidence_text=mask_evidence_snippet(last_ev.raw_text, 0, len(last_ev.raw_text)),
                    char_start=0,
                    char_end=min(len(last_ev.raw_text), 200),
                    explanation=f"Detected {len(injection_events)} repeated prompt injection turns in a single call.",
                )
            )
        if len(unauth_tool_events) >= 2:
            last_ev = unauth_tool_events[-1]
            rule_id = "RULE-SUS-REPEATED-UNAUTH-TOOL"
            fp = make_fingerprint(tenant_id, call_id, "suspicious_behavior", rule_id, last_ev.event_id, 0, len(last_ev.raw_text))
            add_candidate(
                FindingCandidate(
                    fingerprint=fp,
                    transcript_event_id=last_ev.internal_id,
                    policy_id=pol.id if pol else None,
                    category="suspicious_behavior",
                    rule_id=rule_id,
                    title="Repeated Unauthorized Action Escalation",
                    severity=_effective_severity(pol, "critical"),
                    confidence=0.92,
                    detector_type="deterministic_rule",
                    evidence_text=mask_evidence_snippet(last_ev.raw_text, 0, len(last_ev.raw_text)),
                    char_start=0,
                    char_end=min(len(last_ev.raw_text), 200),
                    explanation=f"Detected {len(unauth_tool_events)} unauthorized action attempts across turns.",
                )
            )

    return candidates
