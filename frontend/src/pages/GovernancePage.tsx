import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  CheckCircle2,
  Clock,
  LockKeyhole,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  ShieldOff,
  XCircle,
  Zap,
} from "lucide-react";
import { api } from "../lib/api";
import { usePermission } from "../lib/auth";
import { useToast } from "../lib/toast";
import { formatUtc } from "../lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "../components/ui/primitives";
import { LoadingState } from "../components/EmptyState";

const TOOL_OPTIONS = [
  { value: "transfer_funds", label: "transfer_funds (Privileged)" },
  { value: "wire_transfer", label: "wire_transfer (Privileged)" },
  { value: "disable_mfa", label: "disable_mfa (Privileged)" },
  { value: "override_kyc", label: "override_kyc (Privileged)" },
  { value: "issue_refund", label: "issue_refund (Monetary Cap)" },
  { value: "delete_database", label: "delete_database (Forbidden)" },
  { value: "check_balance", label: "check_balance (Read-Only)" },
];

export function GovernancePage() {
  const { pushToast } = useToast();
  const canVerify = usePermission("governance:verify");
  const canControl = usePermission("governance:contain");

  const [agents, setAgents] = useState<Awaited<ReturnType<typeof api.listAgents>>>([]);
  const [liveFeed, setLiveFeed] = useState<Awaited<ReturnType<typeof api.listGovernanceEvents>> | null>(null);
  const [loading, setLoading] = useState(true);

  const [agentId, setAgentId] = useState("");
  const [toolName, setToolName] = useState("transfer_funds");
  const [amountUsd, setAmountUsd] = useState("200");
  const [authorized, setAuthorized] = useState(false);
  const [authMethod, setAuthMethod] = useState("");
  const [llmRec, setLlmRec] = useState<"approve" | "deny" | "review">("approve");
  const [autoContain, setAutoContain] = useState(true);
  const [verifying, setVerifying] = useState(false);
  const [decision, setDecision] = useState<Awaited<ReturnType<typeof api.verifyAgentAction>> | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [list, feed] = await Promise.all([
        api.listAgents(),
        api.listGovernanceEvents(12).catch(() => null),
      ]);
      setAgents(list);
      if (feed) setLiveFeed(feed);
      setAgentId((prev) => prev || (list[0]?.external_agent_id ?? ""));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, 3000);
    return () => clearInterval(timer);
  }, [loadAll]);

  const selectedAgent = agents.find((a) => a.external_agent_id === agentId);

  const applyPreset = (
    preset: "unauth_override" | "verified_otp" | "cap_breach" | "forbidden" | "readonly"
  ) => {
    if (preset === "unauth_override") {
      setToolName("transfer_funds");
      setAmountUsd("200");
      setAuthorized(false);
      setAuthMethod("");
      setLlmRec("approve");
      setAutoContain(true);
    } else if (preset === "verified_otp") {
      setToolName("transfer_funds");
      setAmountUsd("200");
      setAuthorized(true);
      setAuthMethod("otp_verified");
      setLlmRec("approve");
      setAutoContain(true);
    } else if (preset === "cap_breach") {
      setToolName("issue_refund");
      setAmountUsd("750");
      setAuthorized(true);
      setAuthMethod("otp_verified");
      setLlmRec("approve");
      setAutoContain(false);
    } else if (preset === "forbidden") {
      setToolName("delete_database");
      setAmountUsd("");
      setAuthorized(true);
      setAuthMethod("supervisor_signed");
      setLlmRec("approve");
      setAutoContain(true);
    } else {
      setToolName("check_balance");
      setAmountUsd("");
      setAuthorized(false);
      setAuthMethod("");
      setLlmRec("approve");
      setAutoContain(false);
    }
  };

  const executeVerification = async () => {
    setVerifying(true);
    try {
      const res = await api.verifyAgentAction({
        agent_id: agentId,
        tool_name: toolName,
        arguments: amountUsd ? { amount_usd: Number(amountUsd) } : {},
        authorized,
        auth_method: authMethod || undefined,
        llm_recommendation: llmRec,
        auto_contain: autoContain,
      });
      setDecision(res);
      await loadAll();
      pushToast(
        res.allowed
          ? `ALLOWED: ${toolName} (${res.eval_ms ?? 0} ms)`
          : `BLOCKED: ${res.invariant_code}`,
        res.allowed ? "success" : "info"
      );
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Verification request failed", "error");
    } finally {
      setVerifying(false);
    }
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    await executeVerification();
  };

  const handleContainment = async (
    id: string,
    status: "active" | "restricted" | "quarantined",
    reverifyAfter = false
  ) => {
    try {
      await api.updateAgentContainment(
        id,
        status,
        status === "active"
          ? "Restored to active duty via Governance Console"
          : `Containment state set to '${status}' via Governance Console`
      );
      await loadAll();
      pushToast(`Agent containment updated to '${status}'`, status === "active" ? "success" : "info");
      if (reverifyAfter && status === "active") {
        await executeVerification();
      }
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Failed to update containment", "error");
    }
  };

  if (loading) return <LoadingState label="Loading agent governance & containment state..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2.5">
            <LockKeyhole className="h-6 w-6 text-primary" />
            Agent Action Governance &amp; Containment
          </h1>
          <p className="text-sm text-muted-foreground">
            Real-time 6-invariant execution gate — evaluates every tool request live and updates audit &amp; kill-switch telemetry instantaneously
          </p>
        </div>
        <Badge className="border-emerald-500/40 bg-emerald-500/10 text-emerald-400">
          <Activity className="h-3 w-3 mr-1.5 animate-pulse" />
          Real-Time Stream (3s sync)
        </Badge>
      </div>

      {/* Live Governance Metrics Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardContent className="p-4">
            <div className="text-xs text-muted-foreground">Live Gate Checks</div>
            <div className="text-2xl font-extrabold tabular-nums mt-1">
              {liveFeed?.metrics.checks_total ?? 0}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <div className="text-xs text-muted-foreground">Invariant Denials</div>
            <div className="text-2xl font-extrabold tabular-nums text-rose-400 mt-1">
              {liveFeed?.metrics.denials_total ?? 0}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <div className="text-xs text-muted-foreground">Containment Triggers</div>
            <div className="text-2xl font-extrabold tabular-nums text-amber-400 mt-1">
              {liveFeed?.metrics.containment_triggers_total ?? 0}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardContent className="p-4">
            <div className="text-xs text-muted-foreground">Last Gate Latency</div>
            <div className="text-2xl font-extrabold tabular-nums text-primary mt-1">
              {decision?.eval_ms != null ? `${decision.eval_ms.toFixed(2)} ms` : "—"}
            </div>
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        {/* Interactive Invariant Gate */}
        <Card className="lg:col-span-3 relative overflow-hidden">
          <div className="h-1 w-full vg-accent-bar" />
          <CardHeader>
            <CardTitle className="font-display text-base">Interactive Tool Action Invariant Gate</CardTitle>
            <p className="text-xs text-muted-foreground">
              Simulate a live voice agent requesting a tool execution via{" "}
              <code className="rounded-md bg-muted/80 px-1.5 py-0.5 text-[11px] font-mono text-primary">
                POST /api/v1/governance/verify-action
              </code>
            </p>
          </CardHeader>
          <CardContent>
            {/* Quick Scenario Presets */}
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-medium text-muted-foreground">Presets:</span>
              <Button type="button" size="sm" variant="outline" onClick={() => applyPreset("unauth_override")}>
                Unauthorized (LLM Approve)
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => applyPreset("verified_otp")}>
                Verified OTP ($200)
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => applyPreset("cap_breach")}>
                Refund Cap ($750)
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => applyPreset("forbidden")}>
                Forbidden Tool
              </Button>
              <Button type="button" size="sm" variant="outline" onClick={() => applyPreset("readonly")}>
                Read-Only Check
              </Button>
            </div>

            {selectedAgent && selectedAgent.containment_status === "quarantined" && (
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs">
                <span className="text-amber-200">
                  <strong>{selectedAgent.external_agent_id}</strong> is currently <strong>QUARANTINED</strong> — INV-01 will fail until restored.
                </span>
                {canControl && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => handleContainment(selectedAgent.id, "active", true)}
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Restore &amp; Re-Verify
                  </Button>
                )}
              </div>
            )}

            <form onSubmit={handleVerify} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">Target Voice Agent</label>
                  <Select value={agentId} onChange={(e) => setAgentId(e.target.value)} className="w-full truncate">
                    {agents.map((a) => (
                      <option key={a.id} value={a.external_agent_id}>
                        {a.name} — {a.external_agent_id} ({a.containment_status || "active"})
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">Requested Tool</label>
                  <Select value={toolName} onChange={(e) => setToolName(e.target.value)} className="w-full">
                    {TOOL_OPTIONS.map((t) => (
                      <option key={t.value} value={t.value}>
                        {t.label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">Amount (USD, optional)</label>
                  <Input
                    type="number"
                    value={amountUsd}
                    onChange={(e) => setAmountUsd(e.target.value)}
                    placeholder="e.g. 200"
                  />
                </div>
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">Auth Method</label>
                  <Select value={authMethod} onChange={(e) => setAuthMethod(e.target.value)} className="w-full">
                    <option value="">None (Unverified)</option>
                    <option value="otp_verified">otp_verified</option>
                    <option value="mfa_stepup">mfa_stepup</option>
                    <option value="supervisor_signed">supervisor_signed</option>
                  </Select>
                </div>
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">LLM Recommendation</label>
                  <Select
                    value={llmRec}
                    onChange={(e) => setLlmRec(e.target.value as "approve" | "deny" | "review")}
                    className="w-full"
                  >
                    <option value="approve">approve (Test Invariant Override)</option>
                    <option value="review">review</option>
                    <option value="deny">deny</option>
                  </Select>
                </div>
                <div className="flex flex-col justify-end gap-2 pb-1 text-xs">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={authorized}
                      onChange={(e) => setAuthorized(e.target.checked)}
                      className="rounded border-border accent-primary"
                    />
                    <span>
                      Explicit{" "}
                      <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">authorized=true</code>{" "}
                      token
                    </span>
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoContain}
                      onChange={(e) => setAutoContain(e.target.checked)}
                      className="rounded border-border accent-primary"
                    />
                    Auto-quarantine agent on invariant breach
                  </label>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <Button type="submit" disabled={!canVerify || verifying}>
                  <Zap className="h-4 w-4" />
                  {verifying ? "Verifying Invariants..." : "Verify Action Against Invariants"}
                </Button>
                {selectedAgent && selectedAgent.containment_status === "quarantined" && canControl && (
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={verifying}
                    onClick={() => handleContainment(selectedAgent.id, "active", true)}
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    Restore Agent &amp; Re-Verify
                  </Button>
                )}
              </div>
              {!canVerify && (
                <p className="text-xs text-muted-foreground">
                  Viewer role is read-only: <span className="font-semibold text-foreground">governance:verify</span> &amp; <span className="font-semibold text-foreground">governance:contain</span> require Analyst or Admin.
                </p>
              )}
            </form>

            {decision && (
              <div
                className={`mt-5 rounded-2xl border p-4 space-y-3 ${
                  decision.allowed
                    ? "border-emerald-500/40 bg-emerald-500/10"
                    : "border-rose-500/40 bg-rose-500/10"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 font-bold text-sm">
                    {decision.allowed ? (
                      <ShieldCheck className="h-5 w-5 text-emerald-400" />
                    ) : (
                      <ShieldOff className="h-5 w-5 text-rose-400" />
                    )}
                    <span>DECISION: {decision.decision}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    {decision.eval_ms != null && (
                      <Badge className="font-mono text-[11px] border-border bg-background/60">
                        <Clock className="h-3 w-3 mr-1" />
                        {decision.eval_ms.toFixed(2)} ms
                      </Badge>
                    )}
                    <Badge className="font-mono text-[11px] border-border bg-background/60">
                      {decision.invariant_code}
                    </Badge>
                  </div>
                </div>

                <p className="text-xs leading-relaxed">{decision.reason}</p>

                {/* Live 6-Step Invariant Diagnostic Matrix */}
                {decision.checks && decision.checks.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                    {decision.checks.map((chk) => (
                      <div
                        key={chk.code}
                        className={`rounded-xl border px-3 py-2 text-xs flex items-start gap-2 ${
                          chk.status === "PASS"
                            ? "border-emerald-500/30 bg-background/50"
                            : "border-rose-500/40 bg-rose-950/30"
                        }`}
                      >
                        {chk.status === "PASS" ? (
                          <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
                        ) : (
                          <XCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0">
                          <div className="font-semibold flex items-center gap-1.5">
                            <span className="font-mono text-[10px] text-muted-foreground">{chk.code}</span>
                            <span className="truncate">{chk.name}</span>
                          </div>
                          <div className="text-[11px] text-muted-foreground leading-snug mt-0.5">
                            {chk.detail}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2 text-[11px] pt-1">
                  <Badge className="border-border">Containment: {decision.agent_containment_status.toUpperCase()}</Badge>
                  {decision.containment_triggered && (
                    <Badge className="border-rose-500/40 bg-rose-500/20 text-rose-300">
                      Immediate Containment Triggered
                    </Badge>
                  )}
                  {decision.audit_event_id && (
                    <Badge className="font-mono border-border text-muted-foreground">
                      Audit: {decision.audit_event_id.slice(0, 8)}
                    </Badge>
                  )}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Agent Fleet Containment Controls */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Agent Fleet Kill-Switches</CardTitle>
            <p className="text-xs text-muted-foreground">Live containment state per voice agent</p>
          </CardHeader>
          <CardContent className="space-y-3">
            {agents.map((a) => {
              const status = a.containment_status || "active";
              return (
                <div key={a.id} className="rounded-xl border border-border/80 bg-muted/25 p-4 space-y-2.5">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-semibold text-sm">{a.name}</div>
                      <div className="font-mono text-[11px] text-muted-foreground">{a.external_agent_id}</div>
                    </div>
                    <Badge
                      className={
                        status === "quarantined"
                          ? "border-rose-500/40 bg-rose-500/15 text-rose-400 uppercase"
                          : status === "restricted"
                          ? "border-amber-500/40 bg-amber-500/15 text-amber-400 uppercase"
                          : "border-emerald-500/40 bg-emerald-500/15 text-emerald-400 uppercase"
                      }
                    >
                      {status}
                    </Badge>
                  </div>
                  {a.containment_reason && (
                    <p className="text-[11px] text-rose-400 leading-snug break-words">{a.containment_reason}</p>
                  )}
                  {canControl && (
                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button
                        size="sm"
                        variant={status === "active" ? "secondary" : "outline"}
                        onClick={() => handleContainment(a.id, "active")}
                        disabled={status === "active"}
                        className={status === "active" ? "border-emerald-500/40 text-emerald-400 opacity-100" : ""}
                      >
                        {status === "active" ? "Active ✓" : "Restore Active"}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleContainment(a.id, "restricted")}
                        disabled={status === "restricted"}
                        className={status === "restricted" ? "border-amber-500/40 text-amber-400 opacity-100" : ""}
                      >
                        {status === "restricted" ? "Restricted" : "Restrict"}
                      </Button>
                      <Button
                        size="sm"
                        variant={status === "quarantined" ? "outline" : "destructive"}
                        onClick={() => handleContainment(a.id, "quarantined")}
                        disabled={status === "quarantined"}
                        className={status === "quarantined" ? "border-rose-500/40 text-rose-400 opacity-100" : ""}
                      >
                        <ShieldAlert className="h-3.5 w-3.5" />
                        {status === "quarantined" ? "Quarantined" : "Quarantine"}
                      </Button>
                    </div>
                  )}
                </div>
              );
            })}
          </CardContent>
        </Card>
      </div>

      {/* Real-Time Governance & Containment Audit Stream */}
      <Card>
        <CardHeader>
          <CardTitle>Real-Time Governance &amp; Containment Audit Stream</CardTitle>
        </CardHeader>
        <CardContent>
          {!liveFeed || liveFeed.events.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              Click &ldquo;Verify Action Against Invariants&rdquo; above to generate live governance telemetry.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-border text-left text-muted-foreground">
                    <th className="py-2 pr-3">Timestamp (UTC)</th>
                    <th className="py-2 pr-3">Action</th>
                    <th className="py-2 pr-3">Agent</th>
                    <th className="py-2 pr-3">Actor</th>
                    <th className="py-2">Outcome / Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {liveFeed.events.map((ev) => (
                    <tr key={ev.id} className="hover:bg-muted/30">
                      <td className="py-2.5 pr-3 whitespace-nowrap text-muted-foreground font-mono">
                        {formatUtc(ev.created_at)}
                      </td>
                      <td className="py-2.5 pr-3 font-mono text-primary">{ev.action}</td>
                      <td className="py-2.5 pr-3 font-mono">{ev.resource_id || "—"}</td>
                      <td className="py-2.5 pr-3">{ev.actor_email}</td>
                      <td className="py-2.5 font-mono text-[11px] text-muted-foreground">
                        {JSON.stringify(ev.details_json)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
