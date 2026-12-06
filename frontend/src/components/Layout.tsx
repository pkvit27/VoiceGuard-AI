import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  Bell,
  FileBarChart,
  FlaskConical,
  LayoutDashboard,
  LockKeyhole,
  LogOut,
  Menu,
  Moon,
  Palette,
  PhoneCall,
  ScrollText,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sun,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import { AccentPalette, useTheme } from "../lib/theme";
import { cn } from "../lib/utils";
import { Badge, Button } from "./ui/primitives";

const NAV_GROUPS = [
  {
    title: "Monitoring & Invariants",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
      { to: "/live", label: "Live Monitoring", icon: Activity },
      { to: "/governance", label: "Action Governance", icon: LockKeyhole },
      { to: "/calls", label: "Calls", icon: PhoneCall },
      { to: "/alerts", label: "Alerts", icon: Bell },
    ],
  },
  {
    title: "Policy & Compliance",
    items: [
      { to: "/policies", label: "Policies", icon: ShieldAlert },
      { to: "/evaluation", label: "Evaluation Lab", icon: FlaskConical },
      { to: "/audit-logs", label: "Audit Logs", icon: ScrollText },
      { to: "/reports", label: "Reports", icon: FileBarChart },
    ],
  },
  {
    title: "Access & System",
    items: [{ to: "/settings", label: "Credentials & Settings", icon: Settings }],
  },
];

const ACCENTS: Array<{ id: AccentPalette; label: string; dot: string }> = [
  { id: "violet", label: "Violet", dot: "bg-violet-500" },
  { id: "emerald", label: "Emerald", dot: "bg-emerald-500" },
  { id: "cyan", label: "Cyan", dot: "bg-cyan-500" },
  { id: "crimson", label: "Crimson", dot: "bg-rose-500" },
];

export function Layout() {
  const { user, tenant, logout } = useAuth();
  const { theme, accent, toggleTheme, setAccent } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [systemHealthy, setSystemHealthy] = useState<boolean>(true);
  const [llmMode, setLlmMode] = useState<string>("demo");

  useEffect(() => {
    api
      .health()
      .then((h) => {
        setSystemHealthy(h.status === "healthy");
        setLlmMode(h.llm_mode);
      })
      .catch(() => setSystemHealthy(false));
  }, []);

  const roleStyle =
    user?.role === "admin"
      ? "bg-violet-500/15 border-violet-500/35 text-violet-400"
      : user?.role === "analyst"
      ? "bg-cyan-500/15 border-cyan-500/35 text-cyan-400"
      : "bg-slate-500/15 border-slate-500/35 text-slate-300";

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between p-4">
      <div>
        <div className="flex items-center gap-3 px-2 pb-5 border-b border-border/70">
          <div className="relative flex h-10 w-10 items-center justify-center rounded-xl vg-gradient-btn text-white shadow-lg shadow-primary/30">
            <ShieldCheck className="h-5 w-5" />
            <span className="absolute -bottom-0.5 -right-0.5 h-2.5 w-2.5 rounded-full border-2 border-card bg-emerald-400" />
          </div>
          <div>
            <div className="font-display text-sm font-bold tracking-tight">VoiceGuard AI</div>
            <div className="text-[11px] text-muted-foreground">Safety &amp; Invariants</div>
          </div>
        </div>

        <nav className="mt-4 space-y-5" aria-label="Primary Navigation">
          {NAV_GROUPS.map((group) => (
            <div key={group.title} className="space-y-1">
              <div className="px-2.5 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground/70">
                {group.title}
              </div>
              {group.items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => setMobileOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      "group relative flex items-center gap-3 rounded-xl px-3 py-2 text-[13px] font-medium transition-all duration-150",
                      isActive
                        ? "bg-primary/14 text-primary border border-primary/30 shadow-sm shadow-primary/10"
                        : "text-muted-foreground hover:bg-muted/60 hover:text-foreground border border-transparent"
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <span className="absolute left-0 top-2 bottom-2 w-1 rounded-r-full vg-accent-bar" />
                      )}
                      <item.icon
                        className={cn(
                          "h-4 w-4 shrink-0 transition-transform duration-150 group-hover:scale-105",
                          isActive ? "text-primary" : "text-muted-foreground group-hover:text-foreground"
                        )}
                      />
                      <span className="truncate">{item.label}</span>
                    </>
                  )}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
      </div>

      <div className="border-t border-border/70 pt-4 space-y-3">
        {/* Accent Color Switcher */}
        <div className="rounded-xl border border-border/80 bg-muted/25 px-3 py-2.5">
          <div className="flex items-center justify-between text-[11px] text-muted-foreground mb-2">
            <span className="flex items-center gap-1.5 font-medium">
              <Palette className="h-3 w-3 text-primary" />
              Accent Theme
            </span>
            <span className="capitalize font-mono text-[10px] text-foreground/80">{accent}</span>
          </div>
          <div className="flex items-center gap-2.5">
            {ACCENTS.map((a) => (
              <button
                key={a.id}
                type="button"
                aria-label={`Set ${a.label} color theme`}
                onClick={() => setAccent(a.id)}
                className={cn(
                  "h-5 w-5 rounded-full transition-all duration-150",
                  a.dot,
                  accent === a.id
                    ? "ring-2 ring-offset-2 ring-offset-card ring-foreground scale-110 shadow-sm"
                    : "opacity-60 hover:opacity-100 hover:scale-105"
                )}
              />
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-border/80 bg-gradient-to-br from-muted/50 to-muted/20 p-3 text-xs space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <div className="font-semibold truncate text-foreground">{user?.full_name}</div>
            <span className="h-2 w-2 rounded-full bg-emerald-400 shrink-0" title="Authenticated session" />
          </div>
          <div className="text-muted-foreground truncate text-[11px]">{tenant?.name}</div>
          <div className="pt-1 flex items-center justify-between">
            <span
              className={cn(
                "inline-block rounded-md border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider",
                roleStyle
              )}
            >
              {user?.role}
            </span>
            <span className="text-[10px] text-muted-foreground font-mono">JWT + RBAC</span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            className="flex-1"
            onClick={toggleTheme}
            aria-label="Toggle color theme"
          >
            {theme === "dark" ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5" />}
            {theme === "dark" ? "Light" : "Dark"}
          </Button>
          <Button variant="outline" size="sm" onClick={logout} aria-label="Sign out" title="Sign out">
            <LogOut className="h-3.5 w-3.5" />
          </Button>
        </div>

        <div className="pt-1 text-center text-[11px] font-medium text-muted-foreground">
          Made by <span className="font-semibold text-primary">Prince</span>
        </div>
      </div>
    </div>
  );

  return (
    <div className="flex min-h-screen bg-transparent text-foreground">
      <aside className="hidden lg:block w-68 shrink-0 border-r border-border/75 bg-card/75 backdrop-blur-2xl sticky top-0 h-screen overflow-y-auto">
        {sidebarContent}
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div className="w-68 bg-card border-r border-border h-full overflow-y-auto">{sidebarContent}</div>
          <div className="flex-1 bg-black/60 backdrop-blur-sm" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 flex items-center justify-between border-b border-border/75 bg-card/70 backdrop-blur-2xl px-4 md:px-7 py-3">
          <div className="flex items-center gap-3">
            <button
              aria-label="Toggle menu"
              onClick={() => setMobileOpen(!mobileOpen)}
              className="lg:hidden p-1.5 rounded-lg hover:bg-muted"
            >
              {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
            <div className="flex items-center gap-2.5 text-xs">
              <span
                className={cn(
                  "h-2.5 w-2.5 rounded-full vg-pulse-glow",
                  systemHealthy ? "bg-emerald-400 shadow-[0_0_10px_#34d399]" : "bg-rose-400"
                )}
              />
              <span className="font-semibold text-foreground">
                {systemHealthy ? "Guardrails & Cross-Call Correlation Active" : "System Degraded"}
              </span>
              <span className="hidden sm:inline text-muted-foreground">•</span>
              <span className="hidden sm:inline rounded-md bg-muted/60 px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
                tenant:{tenant?.slug || tenant?.id}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Badge className="hidden sm:inline-flex border-primary/35 bg-primary/10 text-primary font-mono text-[11px]">
              LLM: {llmMode.toUpperCase()}
            </Badge>
            <Badge className="border-emerald-500/35 bg-emerald-500/12 text-emerald-400 text-[11px]">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              Auto-Containment Armed
            </Badge>
          </div>
        </header>

        <main className="flex-1 p-5 md:p-8 max-w-[1480px] w-full mx-auto">
          <Outlet />
        </main>

        <footer className="border-t border-border/60 bg-card/40 backdrop-blur-md px-5 md:px-8 py-3 text-xs text-muted-foreground flex flex-wrap items-center justify-between gap-2">
          <span>VoiceGuard AI • Safety, Governance &amp; Invariant Verification</span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-primary/10 px-3 py-0.5 text-[11px] font-semibold text-primary">
            Made by Prince
          </span>
        </footer>
      </div>
    </div>
  );
}
