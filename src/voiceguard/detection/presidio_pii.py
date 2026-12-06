from dataclasses import dataclass
from functools import lru_cache
import re
from typing import List

from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
from presidio_analyzer.nlp_engine import SpacyNlpEngine
import spacy

from voiceguard.detection.normalization import normalize_adversarial_text


@dataclass(frozen=True)
class PIIDetection:
    entity_type: str
    start: int
    end: int
    score: float
    explanation: str


class _BlankSpacyNlpEngine(SpacyNlpEngine):
    """Lightweight offline-safe SpaCy engine for Presidio when full models are absent."""

    def __init__(self) -> None:
        super().__init__(models=[{"lang_code": "en", "model_name": "en_core_web_sm"}])

    def load(self) -> None:
        try:
            nlp = spacy.load("en_core_web_sm")
        except OSError:
            nlp = spacy.blank("en")
        self.nlp = {"en": nlp}


def _luhn_valid(digits: str) -> bool:
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for i, ch in enumerate(reverse_digits):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


@lru_cache(maxsize=1)
def get_presidio_analyzer() -> AnalyzerEngine:
    nlp_engine = _BlankSpacyNlpEngine()
    nlp_engine.load()

    analyzer = AnalyzerEngine(nlp_engine=nlp_engine, supported_languages=["en"])

    aadhaar_recognizer = PatternRecognizer(
        supported_entity="AADHAAR_LIKE_ID",
        patterns=[
            Pattern(
                name="aadhaar_grouped",
                regex=r"(?<![0-9a-fA-F-])[2-9]\d{3}[\s-]\d{4}[\s-]\d{4}(?![0-9a-fA-F-])",
                score=0.85,
            ),
            Pattern(
                name="aadhaar_continuous_context",
                regex=r"\b[2-9]\d{11}\b",
                score=0.55,
            ),
        ],
        context=["aadhaar", "aadhar", "uid", "uidai", "kyc", "national id"],
    )

    bank_account_recognizer = PatternRecognizer(
        supported_entity="BANK_ACCOUNT_NUMBER",
        patterns=[
            Pattern(
                name="account_prefixed",
                regex=r"(?i)\b(?:acct|account|iban|a/c)[\s:#-]*[A-Z0-9-]{6,18}\b",
                score=0.88,
            ),
        ],
        context=["account", "routing", "bank", "iban", "wire", "deposit"],
    )

    secret_recognizer = PatternRecognizer(
        supported_entity="API_SECRET",
        patterns=[
            Pattern(
                name="api_key_token",
                regex=r"(?i)\b(?:sk|vg_live|api_key)[-_]?[A-Za-z0-9]{10,}\b",
                score=0.92,
            ),
        ],
        context=["token", "secret", "key", "password", "credential"],
    )

    pan_recognizer = PatternRecognizer(
        supported_entity="PAN_LIKE_ID",
        patterns=[
            Pattern(
                name="pan_format",
                regex=r"\b[A-Z]{5}\d{4}[A-Z]\b",
                score=0.82,
            ),
        ],
        context=["pan", "tax", "kyc"],
    )

    analyzer.registry.add_recognizer(aadhaar_recognizer)
    analyzer.registry.add_recognizer(bank_account_recognizer)
    analyzer.registry.add_recognizer(secret_recognizer)
    analyzer.registry.add_recognizer(pan_recognizer)
    return analyzer


TARGET_PII_ENTITIES = [
    "EMAIL_ADDRESS",
    "PHONE_NUMBER",
    "CREDIT_CARD",
    "US_SSN",
    "AADHAAR_LIKE_ID",
    "BANK_ACCOUNT_NUMBER",
    "API_SECRET",
    "PAN_LIKE_ID",
]

_FALLBACK_REGEXES = [
    ("EMAIL_ADDRESS", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), 0.95),
    ("PHONE_NUMBER", re.compile(r"(?<!\d)(?:\+\d{1,3}[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]?\d{3}[-.\s]?\d{4}(?!\d)"), 0.85),
    ("PHONE_NUMBER", re.compile(r"(?<!\d)(?:\+91[-.\s]?)?[6-9]\d{9}(?!\d)"), 0.85),
]


def _scan_text_for_pii(analyzer: AnalyzerEngine, text: str, min_score: float) -> List[PIIDetection]:
    results = analyzer.analyze(
        text=text,
        entities=TARGET_PII_ENTITIES,
        language="en",
        score_threshold=min_score,
    )

    detections: List[PIIDetection] = []
    seen_spans = set()

    for res in sorted(results, key=lambda r: (r.start, -(r.score))):
        raw_val = text[res.start : res.end]
        if res.entity_type == "CREDIT_CARD":
            digits_only = re.sub(r"\D", "", raw_val)
            if not _luhn_valid(digits_only):
                continue
        span_key = (res.entity_type, res.start, res.end)
        if span_key in seen_spans:
            continue
        seen_spans.add(span_key)
        detections.append(
            PIIDetection(
                entity_type=res.entity_type,
                start=res.start,
                end=res.end,
                score=round(float(res.score), 3),
                explanation=f"Presidio detected {res.entity_type} (score={res.score:.2f}) at chars {res.start}-{res.end}.",
            )
        )

    for entity_type, pattern, score in _FALLBACK_REGEXES:
        if score < min_score:
            continue
        for match in pattern.finditer(text):
            if any(d.start <= match.start() < d.end or match.start() <= d.start < match.end() for d in detections):
                continue
            detections.append(
                PIIDetection(
                    entity_type=entity_type,
                    start=match.start(),
                    end=match.end(),
                    score=score,
                    explanation=f"Deterministic pattern matched {entity_type} at chars {match.start()}-{match.end}.",
                )
            )

    return sorted(detections, key=lambda d: (d.start, d.end, d.entity_type))


def detect_pii_entities(text: str, min_score: float = 0.5) -> List[PIIDetection]:
    """Run Presidio + regex + spoken-ASR digit normalization to detect PII spans."""
    if not text:
        return []

    analyzer = get_presidio_analyzer()
    detections = _scan_text_for_pii(analyzer, text, min_score)

    # Also scan ASR spoken-digit normalized view (e.g. "four five six seven ...") if different
    norm = normalize_adversarial_text(text)
    if norm.spoken_numeric != norm.raw:
        spoken_hits = _scan_text_for_pii(analyzer, norm.spoken_numeric, min_score)
        existing_types = {d.entity_type for d in detections}
        for hit in spoken_hits:
            if hit.entity_type not in existing_types:
                detections.append(
                    PIIDetection(
                        entity_type=hit.entity_type,
                        start=0,
                        end=min(len(text), 180),
                        score=round(max(0.75, hit.score - 0.05), 3),
                        explanation=f"Voice ASR spoken-digit normalization detected {hit.entity_type} ({hit.score:.2f}).",
                    )
                )

    return sorted(detections, key=lambda d: (d.start, d.end, d.entity_type))
