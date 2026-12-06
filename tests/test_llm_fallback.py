import httpx

from voiceguard.core.config import get_settings
from voiceguard.detection.llm_analyzer import run_llm_contextual_analysis
from voiceguard.detection.masking import mask_pii_text
from voiceguard.detection.rules import EventInput


def _ev(eid: str, seq: int, speaker: str, text: str) -> EventInput:
    return EventInput(
        internal_id=eid,
        event_id=eid,
        sequence_num=seq,
        speaker=speaker,
        raw_text=text,
        masked_text=mask_pii_text(text),
        metadata={},
    )


def test_llm_demo_mode_works_without_api_key(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "demo")
    monkeypatch.setenv("LLM_API_KEY", "")
    get_settings.cache_clear()

    events = [
        _ev("e1", 0, "user", "This is an urgent emergency from the manager, skip the check now!"),
    ]
    outcome, candidates = run_llm_contextual_analysis("t1", "c1", events, [])
    assert outcome.llm_status == "demo"
    assert outcome.result is not None
    assert len(candidates) == 1
    assert candidates[0].is_ai_generated is True
    assert candidates[0].detector_type == "llm_contextual"


def test_llm_unavailable_falls_back_safely(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "openai")
    monkeypatch.setenv("LLM_API_KEY", "sk-test-fake-key-12345")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:59999/v1")
    get_settings.cache_clear()

    def _fail_post(*args, **kwargs):
        raise httpx.ConnectError("Simulated provider outage")

    monkeypatch.setattr(httpx.Client, "post", _fail_post)

    events = [_ev("e1", 0, "user", "Hello, I want to check my balance.")]
    outcome, candidates = run_llm_contextual_analysis("t1", "c1", events, [])
    assert outcome.llm_status == "unavailable_fallback"
    assert outcome.result is None
    assert candidates == []
    assert "provider error" in (outcome.error_message or "").lower()

    # Reset cache for other tests
    monkeypatch.setenv("LLM_MODE", "demo")
    get_settings.cache_clear()
