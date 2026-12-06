import re
from typing import Any, Dict, List, Tuple

_MASK_PATTERNS: List[Tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[MASKED_EMAIL]"),
    (re.compile(r"(?i)\b(?:sk|vg_live|api_key)[-_]?[A-Za-z0-9]{10,}\b"), "[MASKED_SECRET]"),
    (re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9\-._~+/=]{12,}\b"), r"\1[MASKED_TOKEN]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[MASKED_SSN]"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[MASKED_PAN]"),
    (re.compile(r"(?<![0-9a-fA-F-])[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}(?![0-9a-fA-F-])"), "[MASKED_AADHAAR]"),
    (re.compile(r"(?i)(aadhaar|uid|kyc\s*id)([\s:#-]*)([2-9]\d{11})\b"), r"\1\2[MASKED_AADHAAR]"),
    (re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"), "[MASKED_CARD]"),
    (re.compile(r"(?i)\b((?:acct|account|iban|a/c)[\s:#-]*)([A-Z0-9-]{6,18})\b"), r"\1[MASKED_ACCOUNT]"),
    (re.compile(r"(?<!\d)(?:\+\d{1,3}[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)"), "[MASKED_PHONE]"),
    (re.compile(r"(?<!\d)(?:\+91[-.\s]?)?[6-9]\d{9}(?!\d)"), "[MASKED_PHONE]"),
]


def mask_pii_text(text: str) -> str:
    """Mask sensitive PII tokens in text so raw PII never appears in UI, logs, or exports."""
    if not text:
        return text
    masked = text
    for pattern, replacement in _MASK_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


def mask_pii_dict(obj: Any) -> Any:
    """Recursively mask raw PII inside metadata dicts/lists before exposing in API responses."""
    if isinstance(obj, str):
        return mask_pii_text(obj)
    if isinstance(obj, list):
        return [mask_pii_dict(item) for item in obj]
    if isinstance(obj, dict):
        return {k: mask_pii_dict(v) for k, v in obj.items()}
    return obj


def mask_evidence_snippet(text: str, start: int | None, end: int | None, label: str = "SENSITIVE") -> str:
    """Return a masked evidence excerpt around [start, end] with raw PII redacted."""
    if start is not None and end is not None and 0 <= start < end <= len(text):
        snippet = text[max(0, start - 20) : min(len(text), end + 20)]
    else:
        snippet = text[:220]
    masked = mask_pii_text(snippet)
    if start is not None and end is not None and masked == snippet and 0 <= start < end <= len(text):
        target = text[start:end]
        if target and len(target) >= 4:
            masked = masked.replace(target, f"[MASKED_{label}]")
    return masked.strip()
