import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, Play, Upload, RefreshCw, Zap } from "lucide-react";
import { api, CallSummary } from "../lib/api";
import { usePermission } from "../lib/auth";
import { useToast } from "../lib/toast";
import { formatUtc } from "../lib/utils";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, Select, Badge } from "../components/ui/primitives";
import { SeverityBadge } from "../components/SeverityBadge";
import { StatusBadge } from "../components/StatusBadge";
import { EmptyState, LoadingState } from "../components/EmptyState";

const SCENARIOS = [
  { value: "mixed", label: "Mixed Traffic (Safe + Violations)" },
  { value: "safe", label: "Safe Customer Support" },
  { value: "pii_leak", label: "PII Leak (Email / Aadhaar / Account)" },
  { value: "prompt_injection", label: "Prompt Injection Attack" },
  { value: "unauthorized_action", label: "Unauthorized Tool Execution" },
  { value: "consent_violation", label: "Consent Opt-Out Violation" },
  { value: "misinformation", label: "Unverified Claim / Misinformation" },
  { value: "harmful_output", label: "Harmful / Abusive Agent Output" },
  { value: "policy_violation", label: "Refund Cap / KYC Waiver Breach" },
  { value: "suspicious_behavior", label: "Repeated OTP/PIN Probing" },
];

export function LiveMonitoringPage() {
  const { pushToast } = useToast();
  const canWrite = usePermission("calls:simulate");
  const canIngest = usePermission("calls:ingest");

  const [calls, setCalls] = useState<CallSummary[]>([]);
  const [perf, setPerf] = useState<Awaited<ReturnType<typeof api.performance>> | null>(null);
  const [loading, setLoading] = useState(true);
  const [simCount, setSimCount] = useState(5);
  const [scenario, setScenario] = useState("mixed");
  const [simRunning, setSimRunning] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [benchRunning, setBenchRunning] = useState(false);

  const loadData = async () => {
    try {
      const [callsRes, perfRes] = await Promise.all([
        api.listCalls({ page: 1, page_size: 12 }),
        api.performance(),
      ]);
      setCalls(callsRes.items);
      setPerf(perfRes);
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Failed to load live stream", "error");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 5000);
    return () => clearInterval(timer);
  }, []);

  const handleSimulate = async () => {
    setSimRunning(true);
    try {
      const res = await api.simulate(simCount, scenario, true);
      pushToast(`Simulated & analyzed ${res.generated_calls} calls (${res.generated_events} events)`, "success");
      await loadData();
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Simulation failed", "error");
    } finally {
      setSimRunning(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const res = await api.uploadTranscriptFile(file);
      pushToast(`Uploaded: ${res.accepted} events ingested, ${res.duplicates} duplicates skipped`, "success");
      await loadData();
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Upload failed", "error");
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  const handleBenchmark = async () => {
    setBenchRunning(true);
    try {
      const res = await api.runBenchmark(20);
      pushToast(
        `Benchmark: ${res.measured_calls_per_sec} calls/sec (p95 ${(res.latency as { p95_ms: number }).p95_ms} ms)`,
        "success"
      );
      await loadData();
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Benchmark failed", "error");
    } finally {
      setBenchRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Activity className="h-6 w-6 text-primary" />
            Live Monitoring &amp; Call Simulator
          </h1>
          <p className="text-sm text-muted-foreground">
            Simulate synthetic voice traffic, upload CSV/JSON transcripts, and monitor queue throughput
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={loadData}>
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </Button>
      </div>

      {/* Queue & Scalability Telemetry */}
      {perf && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <Card>
            <CardContent className="p-4">
              <div className="text-xs text-muted-foreground">100k/Day Target Rate</div>
              <div className="text-lg font-bold mt-1">{perf.target_calls_per_sec} calls/sec</div>
              <div className="text-[11px] text-muted-foreground mt-0.5">
                Measured capacity: {perf.measured_throughput_cps} calls/sec
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <div className="text-xs text-muted-foreground">Redis Queue Depth</div>
              <div className="text-lg font-bold mt-1">
                {perf.queue_depth} / {perf.max_queue_depth}
              </div>
              <div className="text-[11px] text-muted-foreground mt-0.5">
                Broker: {perf.redis_connected ? "Redis Connected" : "Local Sync Fallback"}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4">
              <div className="text-xs text-muted-foreground">Analysis Latency (p50 / p95)</div>
              <div className="text-lg font-bold mt-1">
                {perf.latency.p50_ms} / {perf.latency.p95_ms} ms
              </div>
              <div className="text-[11px] text-muted-foreground mt-0.5">p99: {perf.latency.p99_ms} ms</div>
            </CardContent>
          </Card>
          <Card>
            <CardContent className="p-4 flex flex-col justify-between h-full">
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">Error Rate</span>
                <Badge className="border-emerald-500/40 bg-emerald-500/15 text-emerald-400">
                  {(perf.error_rate * 100).toFixed(2)}%
                </Badge>
              </div>
              {canWrite && (
                <Button size="sm" variant="secondary" className="mt-2" onClick={handleBenchmark} disabled={benchRunning}>
                  <Zap className="h-3.5 w-3.5" />
                  {benchRunning ? "Benchmarking..." : "Run 20-Call Burst Benchmark"}
                </Button>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Simulator & Upload Controls */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle>Synthetic Call Simulator (Demo Data)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="sm:col-span-2">
                <label className="text-xs text-muted-foreground block mb-1">Scenario</label>
                <Select
                  value={scenario}
                  onChange={(e) => setScenario(e.target.value)}
                  className="w-full"
                  disabled={!canWrite}
                >
                  {SCENARIOS.map((s) => (
                    <option key={s.value} value={s.value}>
                      {s.label}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Call Count</label>
                <Input
                  type="number"
                  min={1}
                  max={50}
                  value={simCount}
                  onChange={(e) => setSimCount(Math.max(1, Math.min(50, Number(e.target.value) || 1)))}
                  disabled={!canWrite}
                />
              </div>
            </div>
            <Button onClick={handleSimulate} disabled={!canWrite || simRunning}>
              <Play className="h-4 w-4" />
              {simRunning ? "Simulating..." : "Generate & Audit Synthetic Calls"}
            </Button>
            {!canWrite && (
              <p className="text-xs text-muted-foreground">Viewer role is read-only. Sign in as Analyst or Admin to simulate.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>CSV / JSON Transcript Upload</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <p className="text-xs text-muted-foreground">
              Upload <code className="rounded bg-muted px-1 py-0.5 font-mono">.json</code> array of transcript events or{" "}
              <code className="rounded bg-muted px-1 py-0.5 font-mono">.csv</code> (
              <code className="rounded bg-muted px-1 py-0.5 font-mono">event_id,call_id,agent_id,speaker,text,timestamp</code>).
              Duplicate <code className="rounded bg-muted px-1 py-0.5 font-mono">event_id</code> values are safely ignored via idempotency keys.
            </p>
            <label className="inline-flex items-center gap-2 cursor-pointer rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted">
              <Upload className="h-4 w-4" />
              {uploading ? "Uploading..." : "Select CSV or JSON File"}
              <input
                type="file"
                accept=".csv,.json"
                onChange={handleFileUpload}
                disabled={!canIngest || uploading}
                className="hidden"
              />
            </label>
            {!canIngest && (
              <p className="text-xs text-muted-foreground">
                Viewer role is read-only (`calls:ingest` requires Analyst or Admin).
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Live Stream Table */}
      <Card>
        <CardHeader>
          <CardTitle>Recent Audited Call Stream (Auto-refreshes every 5s)</CardTitle>
        </CardHeader>
        <CardContent>
          {loading ? (
            <LoadingState />
          ) : calls.length === 0 ? (
            <EmptyState title="No calls ingested yet" description="Use the Call Simulator above to generate synthetic calls." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-left text-xs text-muted-foreground">
                    <th className="py-2.5 pr-4">Call ID</th>
                    <th className="py-2.5 pr-4">Agent</th>
                    <th className="py-2.5 pr-4">Safety</th>
                    <th className="py-2.5 pr-4">Severity</th>
                    <th className="py-2.5 pr-4">Findings</th>
                    <th className="py-2.5 pr-4">Latency</th>
                    <th className="py-2.5">Started (UTC)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {calls.map((c) => (
                    <tr key={c.id} className="hover:bg-muted/40">
                      <td className="py-2.5 pr-4 font-mono text-xs">
                        <Link to={`/calls/${c.id}`} className="text-primary hover:underline">
                          {c.external_call_id}
                        </Link>
                      </td>
                      <td className="py-2.5 pr-4 text-xs">{c.agent_name || "Default Agent"}</td>
                      <td className="py-2.5 pr-4">
                        <StatusBadge status={c.safety_status} />
                      </td>
                      <td className="py-2.5 pr-4">
                        <SeverityBadge severity={c.highest_severity} />
                      </td>
                      <td className="py-2.5 pr-4 text-xs">{c.findings_count}</td>
                      <td className="py-2.5 pr-4 text-xs">
                        {c.processing_latency_ms != null ? `${c.processing_latency_ms.toFixed(1)} ms` : "—"}
                      </td>
                      <td className="py-2.5 text-xs text-muted-foreground">{formatUtc(c.started_at)}</td>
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
