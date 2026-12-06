import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldCheck, Lock, Mail, CheckCircle2, LockKeyhole, EyeOff, Activity } from "lucide-react";
import { useAuth } from "../lib/auth";
import { ApiError } from "../lib/api";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "../components/ui/primitives";

const DEMO_ACCOUNTS = [
  { label: "Admin", scope: "Full RBAC", email: "admin@voiceguard.demo", pass: "AdminPass123!" },
  { label: "Security Analyst", scope: "Triage & Contain", email: "analyst@voiceguard.demo", pass: "AnalystPass123!" },
  { label: "Viewer", scope: "Read-Only", email: "viewer@voiceguard.demo", pass: "ViewerPass123!" },
];

const HIGHLIGHTS = [
  {
    icon: LockKeyhole,
    title: "Deterministic Action Governance",
    desc: "Hard-blocks unauthorized tool calls even if an LLM recommends approval.",
  },
  {
    icon: EyeOff,
    title: "Presidio PII Redaction",
    desc: "Masks Aadhaar-like IDs, cards, emails, and secrets before storage or LLM routing.",
  },
  {
    icon: Activity,
    title: "100,000 Calls/Day Architecture",
    desc: "Async Redis + Celery worker pools with bounded queues and idempotent ingestion.",
  },
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("admin@voiceguard.demo");
  const [password, setPassword] = useState("AdminPass123!");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid grid-cols-1 lg:grid-cols-2 bg-transparent">
      {/* Left Enterprise Hero Panel */}
      <div className="hidden lg:flex flex-col justify-between p-12 border-r border-border/75 bg-gradient-to-br from-[#060714] via-[#0d0d26] to-[#17123b] text-slate-100 relative overflow-hidden">
        <div className="absolute -top-28 -left-24 h-96 w-96 rounded-full bg-violet-600/25 blur-3xl pointer-events-none" />
        <div className="absolute top-1/3 -right-24 h-80 w-80 rounded-full bg-cyan-500/20 blur-3xl pointer-events-none" />
        <div className="absolute -bottom-28 left-1/4 h-72 w-72 rounded-full bg-emerald-500/10 blur-3xl pointer-events-none" />

        <div className="relative flex items-center justify-between">
          <div className="flex items-center gap-3.5">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl vg-gradient-btn text-white shadow-lg shadow-violet-500/30">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <div>
              <div className="font-display text-lg font-bold tracking-tight">VoiceGuard AI</div>
              <div className="text-xs text-slate-400">Enterprise Voice Safety &amp; Invariants</div>
            </div>
          </div>
          <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] font-mono text-slate-300">
            v2.0 SOC Console
          </span>
        </div>

        <div className="relative space-y-8 max-w-lg">
          <div className="space-y-3.5">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/35 bg-emerald-500/12 px-3 py-1 text-xs font-medium text-emerald-300">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Zero-Trust Autonomous Agent Auditing
            </span>
            <h1 className="font-display text-4xl font-extrabold tracking-tight leading-[1.12] vg-gradient-text">
              Continuous Invariant Verification for Autonomous Voice Agents
            </h1>
            <p className="text-sm text-slate-300/80 leading-relaxed">
              Audit transcripts in real time, contain compromised agents immediately, and prove compliance with immutable evidence trails.
            </p>
          </div>

          <div className="space-y-3.5">
            {HIGHLIGHTS.map((h) => (
              <div
                key={h.title}
                className="flex items-start gap-3.5 rounded-2xl border border-white/10 bg-white/[0.04] p-4 backdrop-blur-md transition-colors hover:border-white/20 hover:bg-white/[0.06]"
              >
                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-violet-500/25 to-cyan-500/25 border border-white/10 text-cyan-300">
                  <h.icon className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-sm font-semibold text-slate-100">{h.title}</div>
                  <div className="text-xs text-slate-400 mt-0.5 leading-relaxed">{h.desc}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="relative flex items-center justify-between border-t border-white/10 pt-5 text-xs text-slate-400 font-mono">
          <span>Multi-Tenant RBAC • Idempotent Ingestion</span>
          <span className="text-emerald-400">Immutable Audit Ledger</span>
        </div>
      </div>

      {/* Right Sign-In Card */}
      <div className="flex items-center justify-center p-6 md:p-12 relative">
        <div className="w-full max-w-md space-y-6">
          <div className="lg:hidden text-center space-y-2">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl vg-gradient-btn text-white shadow-lg shadow-primary/30">
              <ShieldCheck className="h-7 w-7" />
            </div>
            <h1 className="font-display text-2xl font-bold tracking-tight">VoiceGuard AI</h1>
            <p className="text-sm text-muted-foreground">
              AI Voice Agent Safety &amp; Invariant Verification Platform
            </p>
          </div>

          <Card className="relative overflow-hidden border-border/90">
            <div className="h-1 w-full vg-accent-bar" />
            <CardHeader className="pb-2">
              <CardTitle className="font-display text-xl">Sign in to Security Console</CardTitle>
              <p className="text-xs text-muted-foreground">
                Authenticate with your tenant RBAC credentials or pick a demo role below
              </p>
            </CardHeader>
            <CardContent className="pt-3">
              <form onSubmit={handleSubmit} className="space-y-4">
                {error && (
                  <div
                    role="alert"
                    className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3.5 py-2.5 text-xs text-rose-400"
                  >
                    {error}
                  </div>
                )}

                <div className="space-y-1.5">
                  <label htmlFor="email" className="text-xs font-medium text-muted-foreground">
                    Work Email
                  </label>
                  <div className="relative">
                    <Mail className="h-4 w-4 text-muted-foreground absolute left-3 top-2.5" />
                    <Input
                      id="email"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      className="pl-9"
                      required
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="password" className="text-xs font-medium text-muted-foreground">
                    Password
                  </label>
                  <div className="relative">
                    <Lock className="h-4 w-4 text-muted-foreground absolute left-3 top-2.5" />
                    <Input
                      id="password"
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="pl-9"
                      required
                    />
                  </div>
                </div>

                <Button type="submit" className="w-full h-10" disabled={submitting}>
                  {submitting ? "Authenticating..." : "Sign In"}
                </Button>
              </form>

              <div className="mt-6 border-t border-border/80 pt-4">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground mb-2.5">
                  Quick Fill Demo RBAC Credentials
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {DEMO_ACCOUNTS.map((acc) => {
                    const active = email === acc.email;
                    return (
                      <Button
                        key={acc.label}
                        type="button"
                        aria-label={acc.label}
                        variant={active ? "secondary" : "outline"}
                        size="sm"
                        className={`h-auto py-2 px-2 flex-col gap-0.5 text-[11px] ${
                          active ? "border-primary/50 bg-primary/10 text-primary" : ""
                        }`}
                        onClick={() => {
                          setEmail(acc.email);
                          setPassword(acc.pass);
                        }}
                      >
                        <span className="font-semibold">{acc.label}</span>
                        <span className="text-[9px] font-normal text-muted-foreground">{acc.scope}</span>
                      </Button>
                    );
                  })}
                </div>
              </div>
            </CardContent>
          </Card>

          <p className="text-center text-xs text-muted-foreground">
            Crafted with precision •{" "}
            <span className="inline-flex items-center rounded-full border border-primary/30 bg-primary/10 px-2.5 py-0.5 text-[11px] font-semibold text-primary">
              Made by Prince
            </span>
          </p>
        </div>
      </div>
    </div>
  );
}
