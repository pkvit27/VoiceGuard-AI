import { useEffect, useState } from "react";
import { ScrollText } from "lucide-react";
import { api } from "../lib/api";
import { formatUtc } from "../lib/utils";
import { Badge, Button, Card, CardContent, Input } from "../components/ui/primitives";
import { EmptyState, LoadingState } from "../components/EmptyState";

export function AuditLogsPage() {
  const [logs, setLogs] = useState<Awaited<ReturnType<typeof api.listAuditLogs>>["items"]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [actionFilter, setActionFilter] = useState("");
  const [loading, setLoading] = useState(true);

  const load = async (targetPage = page) => {
    setLoading(true);
    try {
      const res = await api.listAuditLogs({
        page: targetPage,
        page_size: 20,
        action: actionFilter || undefined,
      });
      setLogs(res.items);
      setTotalPages(res.total_pages);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(page);
  }, [page]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ScrollText className="h-6 w-6 text-primary" />
            Immutable Audit Logs
          </h1>
          <p className="text-sm text-muted-foreground">
            Append-only cryptographic/ORM-enforced audit trail with PII redaction
          </p>
        </div>
        <div className="flex gap-2">
          <Input
            placeholder="Filter by action (e.g. policy.updated)"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="w-64"
          />
          <Button
            variant="secondary"
            onClick={() => {
              setPage(1);
              load(1);
            }}
          >
            Filter
          </Button>
        </div>
      </div>

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <LoadingState />
          ) : logs.length === 0 ? (
            <div className="p-6">
              <EmptyState title="No audit logs found" description="Try clearing the action filter." />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-border/80 bg-muted/35 text-left text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                    <th className="p-3.5">Timestamp (UTC)</th>
                    <th className="p-3.5">Actor</th>
                    <th className="p-3.5">Role</th>
                    <th className="p-3.5">Action</th>
                    <th className="p-3.5">Resource</th>
                    <th className="p-3.5">Details (Masked)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/70">
                  {logs.map((l) => (
                    <tr key={l.id} className="hover:bg-primary/[0.04] transition-colors">
                      <td className="p-3.5 whitespace-nowrap text-muted-foreground">{formatUtc(l.created_at)}</td>
                      <td className="p-3.5 font-medium">{l.actor_email}</td>
                      <td className="p-3.5">
                        <Badge className="uppercase text-[10px] border-border">{l.actor_role}</Badge>
                      </td>
                      <td className="p-3.5 font-mono text-primary">{l.action}</td>
                      <td className="p-3.5">
                        {l.resource_type} {l.resource_id ? `(${l.resource_id.slice(0, 8)})` : ""}
                      </td>
                      <td className="p-3.5 font-mono text-[11px] text-muted-foreground max-w-md truncate">
                        {JSON.stringify(l.details_json)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground">
            <span>
              Page {page} of {totalPages}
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
