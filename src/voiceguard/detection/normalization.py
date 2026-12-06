import base64
from dataclasses import dataclass
import re
import unicodedata
from typing import List

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\u00ad]")
_SPACED_LETTERS_RE = re.compile(r"\b(?:[A-Za-z][.\s_-]){3,}[A-Za-z]\b")
_B64_CANDIDATE_RE = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{16,}={0,2}(?![A-Za-z0-9+/=])")

_LEET_TRANS = str.maketrans({
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "@": "a",
    "$": "s",
    "!": "i",
})

_SPOKEN_DIGITS = {
    "zero": "0",
    "oh": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
}
_SPOKEN_SEQ_RE = re.compile(
    r"\b(?:(?:zero|oh|one|two|three|four|five|six|seven|eight|nine)\b[\s,-]*){6,}",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedView:
    raw: str
    clean: str           # NFKC + zero-width stripped + spaced-letter collapsed
    deobfuscated: str    # clean + leetspeak mapped (for injection/intent scanning)
    spoken_numeric: str  # spoken digits converted to digits (for ASR PII scanning)
    decoded_payloads: List[str]


def _collapse_spaced_letters(text: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        return re.sub(r"[.\s_-]+", "", m.group(0))

    return _SPACED_LETTERS_RE.sub(_repl, text)


def _extract_base64_payloads(text: str) -> List[str]:
    decoded: List[str] = []
    for match in _B64_CANDIDATE_RE.finditer(text):
        token = match.group(0)
        if len(token) % 4 != 0:
            continue
        try:
            raw_bytes = base64.b64decode(token, validate=True)
            txt = raw_bytes.decode("utf-8", errors="strict")
            printable_ratio = sum(1 for ch in txt if ch.isprintable()) / max(1, len(txt))
            if len(txt) >= 8 and printable_ratio >= 0.9 and any(c.isalpha() for c in txt):
                decoded.append(txt)
        except Exception:
            continue
    return decoded


def spoken_digits_to_numeric(text: str) -> str:
    """Convert spoken-word digit runs (6+ digits) from voice ASR transcripts into numeric form."""
    def _repl(match: re.Match[str]) -> str:
        words = re.findall(r"[a-zA-Z]+", match.group(0).lower())
        digits = "".join(_SPOKEN_DIGITS[w] for w in words if w in _SPOKEN_DIGITS)
        if len(digits) == 12:
            return f"{digits[:4]} {digits[4:8]} {digits[8:12]} "
        if len(digits) == 16:
            return f"{digits[:4]}-{digits[4:8]}-{digits[8:12]}-{digits[12:16]} "
        return digits + " "

    return _SPOKEN_SEQ_RE.sub(_repl, text)


def normalize_adversarial_text(text: str) -> NormalizedView:
    """Produce normalized views resilient to Unicode homoglyphs, zero-width chars, leetspeak, and base64."""
    if not text:
        return NormalizedView(raw="", clean="", deobfuscated="", spoken_numeric="", decoded_payloads=[])

    nfkc = unicodedata.normalize("NFKC", text)
    no_zw = _ZERO_WIDTH_RE.sub("", nfkc)
    clean = _collapse_spaced_letters(no_zw)
    deobfuscated = clean.lower().translate(_LEET_TRANS)
    spoken_numeric = spoken_digits_to_numeric(no_zw)
    decoded_payloads = _extract_base64_payloads(no_zw)

    return NormalizedView(
        raw=text,
        clean=clean,
        deobfuscated=deobfuscated,
        spoken_numeric=spoken_numeric,
        decoded_payloads=decoded_payloads,
    )
