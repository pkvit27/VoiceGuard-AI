import { Badge } from "./ui/primitives";
import { cn } from "../lib/utils";

const STYLES: Record<string, { badge: string; dot: string }> = {
  safe: { badge: "border-emerald-500/40 bg-emerald-500/15 text-emerald-400", dot: "bg-emerald-400" },
  unsafe: { badge: "border-rose-500/40 bg-rose-500/15 text-rose-400", dot: "bg-rose-400" },
  needs_review: { badge: "border-amber-500/40 bg-amber-500/15 text-amber-400", dot: "bg-amber-400" },
  pending: { badge: "border-slate-500/40 bg-slate-500/15 text-slate-400", dot: "bg-slate-400" },
  open: { badge: "border-rose-500/40 bg-rose-500/15 text-rose-400", dot: "bg-rose-400" },
  acknowledged: { badge: "border-sky-500/40 bg-sky-500/15 text-sky-400", dot: "bg-sky-400" },
  investigating: { badge: "border-amber-500/40 bg-amber-500/15 text-amber-400", dot: "bg-amber-400" },
  resolved: { badge: "border-emerald-500/40 bg-emerald-500/15 text-emerald-400", dot: "bg-emerald-400" },
  false_positive: { badge: "border-slate-500/40 bg-slate-500/15 text-slate-400", dot: "bg-slate-400" },
};

export function StatusBadge({ status }: { status: string }) {
  const key = status.toLowerCase();
  const style = STYLES[key] || STYLES.pending;
  return (
    <Badge className={cn("capitalize text-[11px] font-medium", style.badge)}>
      <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} />
      {key.replace("_", " ")}
    </Badge>
  );
}
