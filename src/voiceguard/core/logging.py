import logging
import re
from typing import Pattern, Tuple

_LOG_REDACTION_PATTERNS: Tuple[Tuple[Pattern[str], str], ...] = (
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[MASKED_EMAIL]"),
    (re.compile(r"\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"), "[MASKED_PHONE]"),
    (re.compile(r"\b(?:\+?91[-.\s]?)?[6-9]\d{9}\b"), "[MASKED_PHONE]"),
    (re.compile(r"(?<![0-9a-fA-F-])[2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4}(?![0-9a-fA-F-])"), "[MASKED_AADHAAR]"),
    (re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"), "[MASKED_CARD]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[MASKED_TOKEN]"),
)


def mask_sensitive_for_log(text: str) -> str:
    masked = text
    for pattern, replacement in _LOG_REDACTION_PATTERNS:
        masked = pattern.sub(replacement, masked)
    return masked


class PIIRedactingFilter(logging.Filter):
    """Prevents raw PII or bearer tokens from ever reaching application logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_sensitive_for_log(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    mask_sensitive_for_log(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: mask_sensitive_for_log(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("voiceguard")
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            '{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}'
        )
        handler.setFormatter(formatter)
        handler.addFilter(PIIRedactingFilter())
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger
