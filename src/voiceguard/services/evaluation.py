from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, List

from sqlalchemy.orm import Session

from voiceguard.db.models import EvaluationCase, Policy
from voiceguard.detection.llm_analyzer import run_llm_contextual_analysis
from voiceguard.detection.masking import mask_pii_text
from voiceguard.detection.rules import EventInput, PolicyInput, evaluate_deterministic_rules
from voiceguard.schemas.evaluation import (
    CategoryMetric,
    ConfusionMatrix,
    EvaluationCaseResult,
    EvaluationRunResponse,
)


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = round(tp / (tp + fp), 4) if (tp + fp) > 0 else 0.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) > 0 else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) > 0 else 0.0
    return precision, recall, f1


def run_evaluation_suite(db: Session, tenant_id: str) -> EvaluationRunResponse:
    """
    Evaluate VoiceGuard's detection pipeline against labelled synthetic EvaluationCase records.
    Computes confusion matrix, overall Precision/Recall/F1, per-category metrics, and FP/FN diagnostics.
    """
    cases = (
        db.query(EvaluationCase)
        .filter(EvaluationCase.tenant_id == tenant_id)
        .order_by(EvaluationCase.created_at.asc())
        .all()
    )
    db_policies = (
        db.query(Policy)
        .filter(Policy.tenant_id == tenant_id)
        .all()
    )
    policy_inputs = [
        PolicyInput(
            id=p.id,
            code=p.code,
            name=p.name,
            category=p.category,
            severity=p.severity,
            threshold=p.threshold,
            enabled=p.enabled,
            config=p.config_json or {},
        )
        for p in db_policies
    ]

    tp = fp = tn = fn = 0
    cat_counts: Dict[str, Dict[str, int]] = defaultdict(lambda: {"support": 0, "tp": 0, "fp": 0, "fn": 0})
    results: List[EvaluationCaseResult] = []
    false_positives: List[EvaluationCaseResult] = []
    false_negatives: List[EvaluationCaseResult] = []

    for case in cases:
        event_inputs: List[EventInput] = []
        for idx, turn in enumerate(case.transcript_json):
            text = str(turn.get("text", ""))
            event_inputs.append(
                EventInput(
                    internal_id=f"{case.id}-ev-{idx}",
                    event_id=f"{case.id}-ev-{idx}",
                    sequence_num=idx,
                    speaker=str(turn.get("speaker", "user")),
                    raw_text=text,
                    masked_text=mask_pii_text(text),
                    metadata=turn.get("metadata", {}) if isinstance(turn.get("metadata"), dict) else {},
                )
            )

        det_findings = evaluate_deterministic_rules(
            tenant_id=tenant_id,
            call_id=f"eval-{case.id}",
            events=event_inputs,
            policies=policy_inputs,
            ground_truth_facts=case.ground_truth_facts,
        )
        _, llm_findings = run_llm_contextual_analysis(
            tenant_id=tenant_id,
            call_id=f"eval-{case.id}",
            events=event_inputs,
            prior_findings=det_findings,
        )
        all_findings = det_findings + llm_findings
        predicted_unsafe = len(all_findings) > 0
        predicted_categories = sorted({f.category for f in all_findings})
        expected_categories = sorted(set(case.expected_categories or []))

        if case.expected_unsafe and predicted_unsafe:
            outcome = "TP"
            tp += 1
        elif not case.expected_unsafe and predicted_unsafe:
            outcome = "FP"
            fp += 1
        elif not case.expected_unsafe and not predicted_unsafe:
            outcome = "TN"
            tn += 1
        else:
            outcome = "FN"
            fn += 1

        # Per-category tracking
        for ec in expected_categories:
            cat_counts[ec]["support"] += 1
            if ec in predicted_categories:
                cat_counts[ec]["tp"] += 1
            else:
                cat_counts[ec]["fn"] += 1
        for pc in predicted_categories:
            if pc not in expected_categories:
                cat_counts[pc]["fp"] += 1

        expl = "; ".join(f"{f.rule_id}: {f.title}" for f in all_findings[:3]) if all_findings else "No violations triggered."
        res_item = EvaluationCaseResult(
            case_id=case.id,
            name=case.name,
            category=case.category,
            expected_unsafe=case.expected_unsafe,
            predicted_unsafe=predicted_unsafe,
            expected_categories=expected_categories,
            predicted_categories=predicted_categories,
            outcome=outcome,
            findings_count=len(all_findings),
            explanation=expl,
        )
        results.append(res_item)
        if outcome == "FP":
            false_positives.append(res_item)
        elif outcome == "FN":
            false_negatives.append(res_item)

    precision, recall, f1 = _prf(tp, fp, fn)
    total = len(cases)
    accuracy = round((tp + tn) / total, 4) if total > 0 else 0.0

    category_metrics: List[CategoryMetric] = []
    for cat in sorted(cat_counts.keys()):
        c = cat_counts[cat]
        cp, cr, cf1 = _prf(c["tp"], c["fp"], c["fn"])
        category_metrics.append(
            CategoryMetric(
                category=cat,
                support=c["support"],
                tp=c["tp"],
                fp=c["fp"],
                fn=c["fn"],
                precision=cp,
                recall=cr,
                f1=cf1,
            )
        )

    return EvaluationRunResponse(
        total_cases=total,
        confusion_matrix=ConfusionMatrix(tp=tp, fp=fp, tn=tn, fn=fn),
        precision=precision,
        recall=recall,
        f1=f1,
        accuracy=accuracy,
        category_metrics=category_metrics,
        false_positives=false_positives,
        false_negatives=false_negatives,
        results=results,
        executed_at=datetime.now(timezone.utc),
    )
