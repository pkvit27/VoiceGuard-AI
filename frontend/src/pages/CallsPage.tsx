import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { api, CallSummary } from "../lib/api";
import { formatUtc } from "../lib/utils";
import { Button, Card, CardContent, Input, Select, Badge } from "../components/ui/primitives";
import { SeverityBadge } from "../components/SeverityBadge";
import { StatusBadge } from "../components/StatusBadge";
import { EmptyState, LoadingState } from "../components/EmptyState";

export function CallsPage() {
  const [items, setItems] = useState<CallSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [safetyStatus, setSafetyStatus] = useState("");
  const [severity, setSeverity] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);

  const fetchCalls = async (targetPage = page) => {
    setLoading(true);
    try {
      const res = await api.listCalls({
        page: targetPage,
        page_size: 15,
        safety_status: safetyStatus || undefined,
        severity: severity || undefined,
        search: search || undefined,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCalls(page);
  }, [page, safetyStatus, severity]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Audited Voice Calls</h1>
        <p className="text-sm text-muted-foreground">
          Inspect safety scores, masked transcripts, and deterministic/AI findings ({total} total calls)
        </p>
      </div>

      <Card>
        <CardContent className="p-4">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="h-4 w-4 text-muted-foreground absolute left-3 top-2.5" />
              <Input
                placeholder="Search by external call ID..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    setPage(1);
                    fetchCalls(1);
                  }
                }}
                className="pl-9"
              />
            </div>
            <Select
              value={safetyStatus}
              onChange={(e) => {
                setPage(1);
                setSafetyStatus(e.target.value);
              }}
            >
              <option value="">All Safety Statuses</option>
              <option value="safe">Safe</option>
              <option value="unsafe">Unsafe</option>
              <option value="needs_review">Needs Review</option>
              <option value="pending">Pending</option>
            </Select>
            <Select
              value={severity}
              onChange={(e) => {
                setPage(1);
                setSeverity(e.target.value);
              }}
            >
              <option value="">All Severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
              <option value="none">None</option>
            </Select>
            <Button
              variant="secondary"
              onClick={() => {
                setPage(1);
                fetchCalls(1);
              }}
            >
              Apply
            </Button>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <LoadingState />
          ) : items.length === 0 ? (
            <div className="p-6">
              <EmptyState title="No calls match filters" description="Adjust search filters or simulate new calls." />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border/80 bg-muted/35 text-left text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    <th className="p-3.5">External Call ID</th>
                    <th className="p-3.5">Agent</th>
                    <th className="p-3.5">Safety</th>
                    <th className="p-3.5">Severity</th>
                    <th className="p-3.5">Risk Score</th>
                    <th className="p-3.5">Findings</th>
                    <th className="p-3.5">Source</th>
                    <th className="p-3.5">Analyzed (UTC)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {items.map((c) => (
                    <tr key={c.id} className="hover:bg-primary/[0.04] transition-colors">
                      <td className="p-3.5 font-mono text-xs">
                        <Link to={`/calls/${c.id}`} className="text-primary font-medium hover:underline">
                          {c.external_call_id}
                        </Link>
                      </td>
                      <td className="p-3.5 text-xs">{c.agent_name || "—"}</td>
                      <td className="p-3.5">
                        <StatusBadge status={c.safety_status} />
                      </td>
                      <td className="p-3.5">
                        <SeverityBadge severity={c.highest_severity} />
                      </td>
                      <td className="p-3.5 text-xs font-semibold">{c.risk_score.toFixed(1)}</td>
                      <td className="p-3.5 text-xs">{c.findings_count}</td>
                      <td className="p-3.5">
                        {c.is_simulated ? (
                          <Badge className="border-sky-500/30 bg-sky-500/10 text-sky-400 text-[10px]">
                            Simulated
                          </Badge>
                        ) : (
                          <Badge className="border-slate-500/30 text-muted-foreground text-[10px]">API</Badge>
                        )}
                      </td>
                      <td className="p-3.5 text-xs text-muted-foreground">{formatUtc(c.analyzed_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground">
            <span>
              Page {page} of {totalPages} ({total} calls)
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                Previous
              </Button>
              <Button size="sm" variant="outline" disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)}>
                Next
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
