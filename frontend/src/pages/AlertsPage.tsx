import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Bell, MessageSquarePlus } from "lucide-react";
import { AlertItem, api } from "../lib/api";
import { usePermission } from "../lib/auth";
import { useToast } from "../lib/toast";
import { formatCategory, formatUtc } from "../lib/utils";
import { Button, Card, CardContent, CardHeader, CardTitle, Select, Textarea } from "../components/ui/primitives";
import { SeverityBadge } from "../components/SeverityBadge";
import { StatusBadge } from "../components/StatusBadge";
import { EmptyState, LoadingState } from "../components/EmptyState";

export function AlertsPage() {
  const { pushToast } = useToast();
  const canTriage = usePermission("alerts:triage");

  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [selected, setSelected] = useState<AlertItem | null>(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [nextStatus, setNextStatus] = useState("investigating");
  const [note, setNote] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const loadAlerts = async () => {
    setLoading(true);
    try {
      const res = await api.listAlerts({
        page: 1,
        page_size: 50,
        status: statusFilter || undefined,
        severity: severityFilter || undefined,
      });
      setAlerts(res.items);
      if (selected) {
        const refreshed = res.items.find((a) => a.id === selected.id) || null;
        setSelected(refreshed);
      } else if (res.items.length > 0) {
        setSelected(res.items[0]);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAlerts();
  }, [statusFilter, severityFilter]);

  const handleTriage = async () => {
    if (!selected) return;
    setSaving(true);
    try {
      const updated = await api.updateAlert(selected.id, {
        status: nextStatus,
        note: note.trim() || undefined,
        resolution_summary: nextStatus === "resolved" ? note.trim() || "Resolved via analyst triage." : undefined,
      });
      setNote("");
      setSelected(updated);
      setAlerts((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      pushToast(`Alert transitioned to '${updated.status}'`, "success");
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Failed to update alert", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <Bell className="h-6 w-6 text-rose-400" />
            Alerts &amp; Incident Investigation
          </h1>
          <p className="text-sm text-muted-foreground">
            Deduplicated 1:1 alert queue per finding with analyst triage notes and audit trail
          </p>
        </div>

        <div className="flex gap-2">
          <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Statuses</option>
            <option value="open">Open</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="investigating">Investigating</option>
            <option value="resolved">Resolved</option>
            <option value="false_positive">False Positive</option>
          </Select>
          <Select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
            <option value="">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
          </Select>
        </div>
      </div>

      {loading ? (
        <LoadingState />
      ) : alerts.length === 0 ? (
        <EmptyState title="No alerts in queue" description="No alerts match your current status/severity filter." />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
          {/* Alert List */}
          <Card className="lg:col-span-3">
            <CardContent className="p-0 divide-y divide-border">
              {alerts.map((a) => (
                <button
                  key={a.id}
                  onClick={() => {
                    setSelected(a);
                    setNextStatus(a.status === "open" ? "investigating" : a.status);
                  }}
                  className={`w-full text-left p-4 transition-colors hover:bg-muted/40 ${
                    selected?.id === a.id ? "bg-primary/10 border-l-2 border-l-primary" : ""
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-medium text-sm">{a.title}</div>
                    <SeverityBadge severity={a.severity} />
                  </div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    <StatusBadge status={a.status} />
                    <span>{formatCategory(a.category)}</span>
                    <span>•</span>
                    <span className="font-mono">{a.external_call_id || a.call_id.slice(0, 8)}</span>
                    <span>•</span>
                    <span>{formatUtc(a.created_at)}</span>
                  </div>
                </button>
              ))}
            </CardContent>
          </Card>

          {/* Investigation Panel */}
          <Card className="lg:col-span-2 h-fit">
            <CardHeader>
              <CardTitle>Incident Investigation</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              {!selected ? (
                <p className="text-xs text-muted-foreground">Select an alert to inspect evidence and triage.</p>
              ) : (
                <>
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <SeverityBadge severity={selected.severity} />
                      <StatusBadge status={selected.status} />
                    </div>
                    <h4 className="text-sm font-semibold pt-1">{selected.title}</h4>
                    <Link
                      to={`/calls/${selected.call_id}`}
                      className="text-xs text-primary hover:underline inline-block"
                    >
                      Inspect Call Trace ({selected.external_call_id || selected.call_id}) →
                    </Link>
                  </div>

                  {selected.evidence_text && (
                    <div className="rounded-lg bg-muted/60 p-2.5 text-xs font-mono break-all">
                      Masked Evidence: &ldquo;{selected.evidence_text}&rdquo;
                    </div>
                  )}
                  {selected.explanation && (
                    <p className="text-xs text-muted-foreground">{selected.explanation}</p>
                  )}

                  {canTriage ? (
                    <div className="border-t border-border pt-3 space-y-3">
                      <div>
                        <label className="text-xs font-medium text-muted-foreground block mb-1">
                          Transition Status
                        </label>
                        <Select
                          value={nextStatus}
                          onChange={(e) => setNextStatus(e.target.value)}
                          className="w-full"
                        >
                          <option value="open">Open</option>
                          <option value="acknowledged">Acknowledged</option>
                          <option value="investigating">Investigating</option>
                          <option value="resolved">Resolved</option>
                          <option value="false_positive">False Positive</option>
                        </Select>
                      </div>
                      <div>
                        <label className="text-xs font-medium text-muted-foreground block mb-1">
                          Investigation Note
                        </label>
                        <Textarea
                          placeholder="Document triage reasoning or remediation action..."
                          value={note}
                          onChange={(e) => setNote(e.target.value)}
                        />
                      </div>
                      <Button onClick={handleTriage} disabled={saving} className="w-full">
                        <MessageSquarePlus className="h-4 w-4" />
                        {saving ? "Saving..." : "Update Incident"}
                      </Button>
                    </div>
                  ) : (
                    <div className="border-t border-border pt-3 text-xs text-muted-foreground">
                      Read-only mode: <span className="font-semibold text-foreground">alerts:triage</span> permission required (Security Analyst or Admin).
                    </div>
                  )}

                  <div className="border-t border-border pt-3 space-y-2">
                    <div className="text-xs font-semibold">Investigation Timeline</div>
                    {selected.investigation_notes.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No investigation notes logged yet.</p>
                    ) : (
                      selected.investigation_notes.map((n, idx) => (
                        <div key={idx} className="rounded-lg border border-border p-2.5 text-xs space-y-1">
                          <div className="flex justify-between text-[11px] text-muted-foreground">
                            <span>{n.author_email}</span>
                            <span>{n.status_change}</span>
                          </div>
                          <p>{n.note}</p>
                        </div>
                      ))
                    )}
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
