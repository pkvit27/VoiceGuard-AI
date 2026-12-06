import threading
from typing import Dict


class _MetricsStore:
    """Thread-safe in-process Prometheus-compatible telemetry counters."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.counters: Dict[str, int] = {
            "voiceguard_http_requests_total": 0,
            "voiceguard_ingest_events_total": 0,
            "voiceguard_ingest_duplicates_total": 0,
            "voiceguard_governance_checks_total": 0,
            "voiceguard_governance_denials_total": 0,
            "voiceguard_containment_triggers_total": 0,
        }
        self.analysis_latency_sum_ms: float = 0.0
        self.analysis_latency_count: int = 0

    def inc(self, name: str, value: int = 1) -> None:
        with self._lock:
            self.counters[name] = self.counters.get(name, 0) + value

    def observe_analysis_ms(self, ms: float) -> None:
        with self._lock:
            self.analysis_latency_sum_ms += ms
            self.analysis_latency_count += 1

    def render_prometheus(self, queue_depth: int = 0) -> str:
        with self._lock:
            lines = [
                "# HELP voiceguard_http_requests_total Total HTTP requests handled",
                "# TYPE voiceguard_http_requests_total counter",
                f"voiceguard_http_requests_total {self.counters['voiceguard_http_requests_total']}",
                "# HELP voiceguard_ingest_events_total Total transcript events ingested",
                "# TYPE voiceguard_ingest_events_total counter",
                f"voiceguard_ingest_events_total {self.counters['voiceguard_ingest_events_total']}",
                "# HELP voiceguard_ingest_duplicates_total Total duplicate events suppressed",
                "# TYPE voiceguard_ingest_duplicates_total counter",
                f"voiceguard_ingest_duplicates_total {self.counters['voiceguard_ingest_duplicates_total']}",
                "# HELP voiceguard_governance_checks_total Total agent action invariant checks",
                "# TYPE voiceguard_governance_checks_total counter",
                f"voiceguard_governance_checks_total {self.counters['voiceguard_governance_checks_total']}",
                "# HELP voiceguard_governance_denials_total Total agent actions blocked by invariants",
                "# TYPE voiceguard_governance_denials_total counter",
                f"voiceguard_governance_denials_total {self.counters['voiceguard_governance_denials_total']}",
                "# HELP voiceguard_containment_triggers_total Total immediate agent containments triggered",
                "# TYPE voiceguard_containment_triggers_total counter",
                f"voiceguard_containment_triggers_total {self.counters['voiceguard_containment_triggers_total']}",
                "# HELP voiceguard_analysis_latency_ms_sum Sum of analysis pipeline latencies in ms",
                "# TYPE voiceguard_analysis_latency_ms_sum counter",
                f"voiceguard_analysis_latency_ms_sum {self.analysis_latency_sum_ms:.3f}",
                "# HELP voiceguard_analysis_latency_ms_count Count of completed analysis runs",
                "# TYPE voiceguard_analysis_latency_ms_count counter",
                f"voiceguard_analysis_latency_ms_count {self.analysis_latency_count}",
                "# HELP voiceguard_queue_depth Current Redis Celery queue depth",
                "# TYPE voiceguard_queue_depth gauge",
                f"voiceguard_queue_depth {queue_depth}",
            ]
            return "\n".join(lines) + "\n"


metrics_store = _MetricsStore()
