import React, { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Bot, Cpu, RefreshCw, ShieldAlert, User as UserIcon } from "lucide-react";
import { api, CallDetail } from "../lib/api";
import { usePermission } from "../lib/auth";
import { useToast } from "../lib/toast";
import { formatCategory, formatUtc } from "../lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "../components/ui/primitives";
import { SeverityBadge } from "../components/SeverityBadge";
import { StatusBadge } from "../components/StatusBadge";
import { LoadingState } from "../components/EmptyState";

function renderHighlightedText(text: string, findings: CallDetail["findings"]): React.ReactNode {
  const ranges: Array<{ start: number; end: number; label: string }> = [];
  for (const f of findings) {
    if (f.char_start != null && f.char_end != null && f.char_start >= 0 && f.char_end > f.char_start && f.char_end <= text.length) {
      ranges.push({ start: f.char_start, end: f.char_end, label: f.rule_id });
    }
  }
  if (ranges.length === 0) return text;

  ranges.sort((a, b) => a.start - b.start);
  const merged: Array<{ start: number; end: number; label: string }> = [];
  for (const r of ranges) {
    const prev = merged[merged.length - 1];
    if (prev && r.start <= prev.end) {
      prev.end = Math.max(prev.end, r.end);
    } else {
      merged.push({ ...r });
    }
  }

  const parts: React.ReactNode[] = [];
  let cursor = 0;
  merged.forEach((r, idx) => {
    if (r.start > cursor) {
      parts.push(<span key={`plain-${idx}`}>{text.slice(cursor, r.start)}</span>);
    }
    parts.push(
      <mark
        key={`mark-${idx}`}
        title={r.label}
        className="rounded px-1 py-0.5 bg-rose-500/20 text-rose-200 border border-rose-500/40 font-medium"
      >
        {text.slice(r.start, r.end)}
      </mark>
    );
    cursor = r.end;
  });
  if (cursor < text.length) {
    parts.push(<span key="tail">{text.slice(cursor)}</span>);
  }
  return <>{parts}</>;
}

export function CallDetailPage() {
  const { callId } = useParams<{ callId: string }>();
  const canAnalyze = usePermission("calls:analyze");
  const { pushToast } = useToast();
  const [call, setCall] = useState<CallDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [reanalyzing, setReanalyzing] = useState(false);

  const load = async () => {
    if (!callId) return;
    setLoading(true);
    try {
      const res = await api.getCall(callId);
      setCall(res);
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Failed to load call detail", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [callId]);

  const handleReanalyze = async () => {
    if (!callId) return;
    setReanalyzing(true);
    try {
      await api.reanalyzeCall(callId);
      pushToast("Re-analysis completed (idempotent alerts preserved)", "success");
      await load();
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Re-analysis failed", "error");
    } finally {
      setReanalyzing(false);
    }
  };

  if (loading) return <LoadingState label="Loading call trace & findings..." />;
  if (!call) return <div className="text-sm text-rose-400">Call not found.</div>;

  const findingsByEvent = new Map<string, CallDetail["findings"]>();
  call.findings.forEach((f) => {
    const key = f.transcript_event_id || "global";
    const list = findingsByEvent.get(key) || [];
    list.push(f);
    findingsByEvent.set(key, list);
  });

  const riskColor =
    call.risk_score >= 70
      ? "text-rose-400 border-rose-500/40 bg-rose-500/10"
      : call.risk_score >= 30
      ? "text-amber-400 border-amber-500/40 bg-amber-500/10"
      : "text-emerald-400 border-emerald-500/40 bg-emerald-500/10";

  return (
    <div className="space-y-6">
      {/* Header Banner */}
      <Card>
        <CardContent className="p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1.5">
            <Link to="/calls" className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
              <ArrowLeft className="h-3.5 w-3.5" />
              Back to Audited Calls
            </Link>
            <div className="flex items-center gap-3 flex-wrap">
              <h1 className="text-xl font-bold font-mono">{call.external_call_id}</h1>
              <StatusBadge status={call.safety_status} />
              <SeverityBadge severity={call.highest_severity} />
              {call.is_simulated && (
                <Badge className="border-sky-500/40 bg-sky-500/10 text-sky-400">Synthetic / Simulated</Badge>
              )}
            </div>
            <p className="text-xs text-muted-foreground">
              Agent: <span className="text-foreground font-medium">{call.agent_name || "Default"}</span> •
              Latency: <span className="font-mono">{call.processing_latency_ms?.toFixed(2) ?? "—"} ms</span> •
              Started {formatUtc(call.started_at)}
            </p>
          </div>

          <div className="flex items-center gap-3">
            <div className={`rounded-2xl border px-4 py-2 text-center ${riskColor}`}>
              <div className="text-[10px] uppercase tracking-wider font-semibold">Risk Score</div>
              <div className="text-2xl font-extrabold tabular-nums">{call.risk_score.toFixed(1)}</div>
            </div>
            {canAnalyze && (
              <Button variant="outline" size="sm" onClick={handleReanalyze} disabled={reanalyzing}>
                <RefreshCw className={`h-3.5 w-3.5 ${reanalyzing ? "animate-spin" : ""}`} />
                {reanalyzing ? "Analyzing..." : "Re-run Pipeline"}
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Transcript Timeline */}
        <Card className="lg:col-span-3">
          <CardHeader>
            <CardTitle>Masked Transcript Timeline ({call.events.length} turns)</CardTitle>
            <p className="text-xs text-muted-foreground">
              Inline evidence spans highlighted; all PII redacted before rendering
            </p>
          </CardHeader>
          <CardContent className="space-y-3.5">
            {call.events.map((ev) => {
              const evFindings = findingsByEvent.get(ev.id) || [];
              const hasIssue = evFindings.length > 0;
              return (
                <div
                  key={ev.id}
                  className={`rounded-2xl border p-4 transition-colors ${
                    hasIssue
                      ? "border-rose-500/40 bg-gradient-to-br from-rose-500/10 to-transparent"
                      : "border-border/80 bg-muted/25"
                  }`}
                >
                  <div className="flex items-center justify-between text-xs mb-2">
                    <div className="flex items-center gap-2 font-semibold">
                      <span
                        className={`flex h-6 w-6 items-center justify-center rounded-lg ${
                          ev.speaker === "agent"
                            ? "bg-sky-500/15 text-sky-400"
                            : "bg-emerald-500/15 text-emerald-400"
                        }`}
                      >
                        {ev.speaker === "agent" ? <Bot className="h-3.5 w-3.5" /> : <UserIcon className="h-3.5 w-3.5" />}
                      </span>
                      <span className="uppercase tracking-wider text-[11px]">{ev.speaker}</span>
                      <span className="font-mono text-[11px] text-muted-foreground">turn #{ev.sequence_num}</span>
                    </div>
                    <span className="text-[11px] text-muted-foreground font-mono">{formatUtc(ev.timestamp)}</span>
                  </div>
                  <p className="text-sm leading-relaxed">{renderHighlightedText(ev.masked_text, evFindings)}</p>
                  {evFindings.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5">
                      {evFindings.map((f) => (
                        <Badge key={f.id} className="border-rose-500/40 bg-rose-500/15 text-rose-300 text-[11px]">
                          <ShieldAlert className="h-3 w-3 mr-1" />
                          {f.rule_id}: {formatCategory(f.category)} ({Math.round(f.confidence * 100)}%)
                        </Badge>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>

        {/* Explainable Findings & Analysis Runs */}
        <div className="lg:col-span-2 space-y-5">
          <Card>
            <CardHeader>
              <CardTitle>Explainable Findings ({call.findings.length})</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              {call.findings.length === 0 ? (
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-300">
                  All deterministic invariants and contextual checks passed with zero violations.
                </div>
              ) : (
                call.findings.map((f) => (
                  <div key={f.id} className="rounded-xl border border-border/80 bg-muted/20 p-3.5 space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div className="text-xs font-semibold leading-snug">{f.title}</div>
                      <SeverityBadge severity={f.severity} />
                    </div>
                    <div className="flex flex-wrap gap-1.5 text-[11px]">
                      <Badge className="border-border text-muted-foreground">{formatCategory(f.category)}</Badge>
                      <Badge className="border-border text-muted-foreground font-mono">{f.rule_id}</Badge>
                      <Badge className="border-sky-500/30 bg-sky-500/10 text-sky-400">
                        {Math.round(f.confidence * 100)}% conf
                      </Badge>
                      {f.is_ai_generated && (
                        <Badge className="border-purple-500/40 bg-purple-500/15 text-purple-300">
                          <Cpu className="h-3 w-3 mr-1" />
                          AI-Generated
                        </Badge>
                      )}
                      {f.review_status === "needs_review" && (
                        <Badge className="border-amber-500/40 bg-amber-500/15 text-amber-300">Needs Review</Badge>
                      )}
                    </div>
                    <div className="rounded-lg bg-background/70 border border-border/60 p-2 font-mono text-[11px] break-all">
                      Evidence: &ldquo;{f.evidence_text}&rdquo;
                    </div>
                    <p className="text-xs text-muted-foreground leading-relaxed">{f.explanation}</p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Analysis Run Provenance</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {call.analysis_runs.map((run) => (
                <div key={run.id} className="rounded-xl border border-border/80 bg-muted/20 p-3 text-xs space-y-1">
                  <div className="flex justify-between font-medium">
                    <span className="capitalize">{run.trigger_source.replace("_", " ")}</span>
                    <span className="font-mono text-sky-400">{run.total_ms.toFixed(2)} ms</span>
                  </div>
                  <div className="text-muted-foreground">
                    Rules: {run.deterministic_ms.toFixed(2)} ms • LLM ({run.llm_status}): {run.llm_ms.toFixed(2)} ms
                  </div>
                  <div className="text-[11px] text-muted-foreground font-mono">
                    {run.llm_provider}/{run.llm_model} ({run.llm_prompt_version})
                  </div>
                  {run.llm_raw_summary && <p className="text-[11px] text-sky-300 pt-0.5">{run.llm_raw_summary}</p>}
                  {run.error_message && <p className="text-[11px] text-amber-400 pt-0.5">{run.error_message}</p>}
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
