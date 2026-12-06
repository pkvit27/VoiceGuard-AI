import { Badge } from "./ui/primitives";
import { cn } from "../lib/utils";

const STYLES: Record<string, { badge: string; dot: string }> = {
  critical: { badge: "border-rose-500/40 bg-rose-500/15 text-rose-400", dot: "bg-rose-400" },
  high: { badge: "border-orange-500/40 bg-orange-500/15 text-orange-400", dot: "bg-orange-400" },
  medium: { badge: "border-amber-500/40 bg-amber-500/15 text-amber-400", dot: "bg-amber-400" },
  low: { badge: "border-sky-500/40 bg-sky-500/15 text-sky-400", dot: "bg-sky-400" },
  none: { badge: "border-slate-500/30 bg-slate-500/10 text-slate-400", dot: "bg-slate-400" },
};

export function SeverityBadge({ severity }: { severity: string }) {
  const key = severity.toLowerCase();
  const style = STYLES[key] || STYLES.none;
  return (
    <Badge className={cn("uppercase tracking-wider text-[10px] font-semibold", style.badge)}>
      <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} />
      {key}
    </Badge>
  );
}
