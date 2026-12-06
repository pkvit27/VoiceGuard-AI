import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  BarChart,
  Bar,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  AreaChart,
  Area,
} from "recharts";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  LockKeyhole,
  PhoneCall,
  ShieldAlert,
  ArrowUpRight,
} from "lucide-react";
import { api, OverviewAnalytics } from "../lib/api";
import { formatCategory } from "../lib/utils";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "../components/ui/primitives";
import { LoadingState } from "../components/EmptyState";

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#f43f5e",
  high: "#fb923c",
  medium: "#fbbf24",
  low: "#38bdf8",
};

export function OverviewPage() {
  const [data, setData] = useState<OverviewAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .overview()
      .then(setData)
      .catch((e) => setError(e.message || "Failed to load overview metrics"))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState label="Loading security telemetry..." />;
  if (error || !data) {
    return (
      <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-400">
        {error || "Unable to load overview data."}
      </div>
    );
  }

  const safeRate = data.total_calls > 0 ? Math.round((data.safe_calls / data.total_calls) * 100) : 100;

  return (
    <div className="space-y-6">
      {/* Header Hero Strip */}
      <div className="relative overflow-hidden rounded-2xl border border-border/80 bg-gradient-to-br from-card/95 via-card/85 to-primary/[0.06] p-6 vg-card-surface">
        <div className="absolute -right-12 -top-12 h-40 w-40 rounded-full bg-primary/15 blur-3xl pointer-events-none" />
        <div className="relative flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 rounded-full border border-primary/30 bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary">
              <span className="h-1.5 w-1.5 rounded-full bg-primary vg-pulse-glow" />
              Real-Time Voice Safety Posture
            </div>
            <h1 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight">Security Overview</h1>
            <p className="text-sm text-muted-foreground max-w-2xl">
              Continuous voice-agent safety verification across deterministic invariants, PII redaction, and contextual analysis
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge className="border-sky-500/40 bg-sky-500/12 text-sky-400">
              <Cpu className="h-3 w-3" />
              AI Mode: {data.llm_mode.toUpperCase()}
            </Badge>
            <Badge className="border-border bg-muted/60 text-muted-foreground font-mono">
              Simulated: {data.simulated_calls_count}
            </Badge>
            <Badge className="border-emerald-500/35 bg-emerald-500/12 text-emerald-400 font-mono">
              Compliance: {safeRate}%
            </Badge>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <Card className="group relative overflow-hidden hover:border-sky-500/40">
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-sky-500 to-cyan-400" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground">Total Audited Calls</CardTitle>
            <div className="h-9 w-9 rounded-xl bg-sky-500/15 border border-sky-500/25 flex items-center justify-center text-sky-400 transition-transform group-hover:scale-105">
              <PhoneCall className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="font-display text-3xl font-extrabold tabular-nums tracking-tight">{data.total_calls}</div>
            <p className="text-xs text-muted-foreground mt-1.5">
              {data.queued_calls} queued • <span className="text-emerald-400 font-semibold">{safeRate}% safe rate</span>
            </p>
          </CardContent>
        </Card>

        <Card className="group relative overflow-hidden hover:border-emerald-500/40">
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-emerald-500 to-rose-500" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground">Safe vs Unsafe</CardTitle>
            <div className="h-9 w-9 rounded-xl bg-emerald-500/15 border border-emerald-500/25 flex items-center justify-center text-emerald-400 transition-transform group-hover:scale-105">
              <CheckCircle2 className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="font-display text-3xl font-extrabold tabular-nums tracking-tight">
              <span className="text-emerald-400">{data.safe_calls}</span>
              <span className="text-muted-foreground/50 mx-1.5 text-xl">/</span>
              <span className="text-rose-400">{data.unsafe_calls}</span>
            </div>
            <p className="text-xs text-muted-foreground mt-1.5">
              +{data.needs_review_calls} flagged for human verification
            </p>
          </CardContent>
        </Card>

        <Card className="group relative overflow-hidden hover:border-rose-500/40">
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-rose-500 to-orange-400" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground">Open Alerts</CardTitle>
            <div className="h-9 w-9 rounded-xl bg-rose-500/15 border border-rose-500/25 flex items-center justify-center text-rose-400 transition-transform group-hover:scale-105">
              <ShieldAlert className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="font-display text-3xl font-extrabold tabular-nums tracking-tight">{data.open_alerts}</div>
            <p className="text-xs text-rose-400 mt-1.5 font-medium">
              {data.critical_alerts} critical severity active
            </p>
          </CardContent>
        </Card>

        <Card className="group relative overflow-hidden hover:border-amber-500/40">
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-amber-400 to-yellow-300" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground">Pipeline Latency (P95)</CardTitle>
            <div className="h-9 w-9 rounded-xl bg-amber-500/15 border border-amber-500/25 flex items-center justify-center text-amber-400 transition-transform group-hover:scale-105">
              <Clock className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="font-display text-3xl font-extrabold tabular-nums tracking-tight">{data.latency.p95_ms} ms</div>
            <p className="text-xs text-muted-foreground mt-1.5 font-mono">
              p50 {data.latency.p50_ms} ms • p99 {data.latency.p99_ms} ms
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>7-Day Call Safety Trend (UTC)</CardTitle>
              <p className="text-xs text-muted-foreground mt-0.5">Safe vs Unsafe &amp; Needs-Review call volume</p>
            </div>
            <div className="flex items-center gap-3 text-xs">
              <span className="flex items-center gap-1.5 text-emerald-400">
                <span className="h-2 w-2 rounded-full bg-emerald-400" /> Safe
              </span>
              <span className="flex items-center gap-1.5 text-rose-400">
                <span className="h-2 w-2 rounded-full bg-rose-400" /> Unsafe
              </span>
            </div>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.daily_trends}>
                <defs>
                  <linearGradient id="safeGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#10b981" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
                  </linearGradient>
                  <linearGradient id="unsafeGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#f43f5e" stopOpacity={0.4} />
                    <stop offset="95%" stopColor="#f43f5e" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0b1222",
                    borderColor: "#1e293b",
                    borderRadius: "10px",
                    fontSize: "12px",
                  }}
                />
                <Area type="monotone" dataKey="safe_calls" name="Safe Calls" stroke="#10b981" strokeWidth={2} fill="url(#safeGrad)" />
                <Area type="monotone" dataKey="unsafe_calls" name="Unsafe / Review" stroke="#f43f5e" strokeWidth={2} fill="url(#unsafeGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Findings by Severity</CardTitle>
            <p className="text-xs text-muted-foreground mt-0.5">Distribution across verified invariant breaches</p>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.severity_breakdown}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" />
                <XAxis dataKey="severity" tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#94a3b8" }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0b1222",
                    borderColor: "#1e293b",
                    borderRadius: "10px",
                    fontSize: "12px",
                  }}
                />
                <Bar dataKey="count" name="Findings" radius={[8, 8, 0, 0]}>
                  {data.severity_breakdown.map((entry) => (
                    <Cell key={entry.severity} fill={SEVERITY_COLORS[entry.severity] || "#38bdf8"} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Category Distribution & Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle>Detection Category Breakdown</CardTitle>
          </CardHeader>
          <CardContent>
            {data.category_breakdown.length === 0 ? (
              <p className="text-xs text-muted-foreground">No findings detected yet.</p>
            ) : (
              <div className="space-y-3.5">
                {data.category_breakdown.map((item) => {
                  const pct = data.total_findings > 0 ? Math.round((item.count / data.total_findings) * 100) : 0;
                  return (
                    <div key={item.category} className="space-y-1.5">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium">{formatCategory(item.category)}</span>
                        <span className="text-muted-foreground font-mono">
                          {item.count} ({pct}%)
                        </span>
                      </div>
                      <div className="h-2 rounded-full bg-muted overflow-hidden">
                        <div
                          className="h-full vg-accent-bar rounded-full transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Invariant Posture &amp; Quick Actions</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between rounded-xl border border-border/80 bg-muted/30 px-4 py-2.5">
              <span className="text-muted-foreground text-xs">Stage 1: Deterministic Rules + Presidio PII</span>
              <Badge className="border-emerald-500/40 bg-emerald-500/15 text-emerald-400">Active</Badge>
            </div>
            <div className="flex items-center justify-between rounded-xl border border-border/80 bg-muted/30 px-4 py-2.5">
              <span className="text-muted-foreground text-xs">Stage 2: Contextual AI Verification</span>
              <Badge className="border-sky-500/40 bg-sky-500/15 text-sky-400">
                {data.llm_mode === "demo" ? "Demo Mode (Offline)" : data.llm_mode}
              </Badge>
            </div>
            <div className="flex items-center justify-between rounded-xl border border-border/80 bg-muted/30 px-4 py-2.5">
              <span className="text-muted-foreground text-xs">Total Verified Findings</span>
              <span className="font-bold font-mono">{data.total_findings}</span>
            </div>

            <div className="pt-2 flex flex-wrap gap-2.5">
              <Link
                to="/governance"
                className="inline-flex items-center gap-1.5 rounded-xl vg-gradient-btn px-4 py-2 text-xs font-semibold text-white hover:brightness-110"
              >
                <LockKeyhole className="h-3.5 w-3.5" />
                Action Governance Gate
              </Link>
              <Link
                to="/live"
                className="inline-flex items-center gap-1.5 rounded-xl border border-border px-3.5 py-2 text-xs font-medium hover:bg-muted"
              >
                <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                Call Simulator
              </Link>
              <Link
                to="/alerts"
                className="inline-flex items-center gap-1.5 rounded-xl border border-border px-3.5 py-2 text-xs font-medium hover:bg-muted"
              >
                Triage Alerts
                <ArrowUpRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
