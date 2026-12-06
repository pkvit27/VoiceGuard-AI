import csv
import io
from datetime import datetime, timezone
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from voiceguard.db.models import Call, Finding, Tenant
from voiceguard.detection.masking import mask_pii_text


def generate_csv_report(
    db: Session,
    tenant_id: str,
    severity: Optional[str] = None,
    safety_status: Optional[str] = None,
) -> str:
    """Generate a PII-masked CSV compliance & incident report scoped strictly to tenant_id."""
    query = db.query(Call).filter(Call.tenant_id == tenant_id)
    if severity:
        query = query.filter(Call.highest_severity == severity)
    if safety_status:
        query = query.filter(Call.safety_status == safety_status)

    calls = query.order_by(Call.created_at.desc()).limit(500).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "call_internal_id",
            "external_call_id",
            "safety_status",
            "highest_severity",
            "risk_score",
            "findings_count",
            "is_simulated",
            "processing_latency_ms",
            "analyzed_at_utc",
            "top_finding_masked_evidence",
        ]
    )

    for c in calls:
        top_finding = (
            db.query(Finding)
            .filter(Finding.call_id == c.id, Finding.tenant_id == tenant_id)
            .order_by(Finding.confidence.desc())
            .first()
        )
        masked_ev = mask_pii_text(top_finding.evidence_text) if top_finding else ""
        writer.writerow(
            [
                c.id,
                c.external_call_id,
                c.safety_status,
                c.highest_severity,
                c.risk_score,
                c.findings_count,
                c.is_simulated,
                c.processing_latency_ms or "",
                c.analyzed_at.isoformat() if c.analyzed_at else "",
                masked_ev,
            ]
        )

    return buf.getvalue()


def generate_pdf_report(
    db: Session,
    tenant_id: str,
    severity: Optional[str] = None,
    safety_status: Optional[str] = None,
) -> bytes:
    """Generate a PII-masked PDF security audit report using ReportLab."""
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    query = db.query(Call).filter(Call.tenant_id == tenant_id)
    if severity:
        query = query.filter(Call.highest_severity == severity)
    if safety_status:
        query = query.filter(Call.safety_status == safety_status)
    calls = query.order_by(Call.created_at.desc()).limit(100).all()

    findings_q = db.query(Finding).filter(Finding.tenant_id == tenant_id)
    if severity:
        findings_q = findings_q.filter(Finding.severity == severity)
    findings = findings_q.order_by(Finding.created_at.desc()).limit(40).all()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="VoiceGuard AI Safety Audit Report")
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("VoiceGuard AI — Voice Agent Safety & Invariant Audit Report", styles["Title"]))
    story.append(
        Paragraph(
            f"Tenant: {tenant.name if tenant else tenant_id} | Generated (UTC): {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 12))

    total_calls = len(calls)
    unsafe_calls = sum(1 for c in calls if c.safety_status == "unsafe")
    review_calls = sum(1 for c in calls if c.safety_status == "needs_review")
    safe_calls = sum(1 for c in calls if c.safety_status == "safe")

    summary_data = [
        ["Metric", "Value"],
        ["Audited Calls (Report Window)", str(total_calls)],
        ["Safe Calls", str(safe_calls)],
        ["Unsafe Calls", str(unsafe_calls)],
        ["Needs Review (e.g., Unverified Claims)", str(review_calls)],
        ["Findings Included (PII Masked)", str(len(findings))],
    ]
    summary_table = Table(summary_data, colWidths=[260, 220])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(summary_table)
    story.append(Spacer(1, 16))
    story.append(Paragraph("Recent Safety Findings (All PII Masked)", styles["Heading2"]))
    story.append(Spacer(1, 6))

    if findings:
        rows = [["Category", "Severity", "Rule ID", "Masked Evidence Excerpt"]]
        for f in findings[:25]:
            rows.append(
                [
                    f.category,
                    f.severity.upper(),
                    f.rule_id,
                    mask_pii_text(f.evidence_text)[:75],
                ]
            )
        t = Table(rows, colWidths=[110, 65, 125, 190])
        t.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("PADDING", (0, 0), (-1, -1), 5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(t)
    else:
        story.append(Paragraph("No findings recorded for the selected filters.", styles["Normal"]))

    doc.build(story)
    return buf.getvalue()
