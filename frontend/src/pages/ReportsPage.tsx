import { useEffect, useState } from "react";
import { Download, FileBarChart } from "lucide-react";
import { api, OverviewAnalytics } from "../lib/api";
import { useToast } from "../lib/toast";
import { Button, Card, CardContent, CardHeader, CardTitle, Select } from "../components/ui/primitives";
import { LoadingState } from "../components/EmptyState";

export function ReportsPage() {
  const { pushToast } = useToast();
  const [overview, setOverview] = useState<OverviewAnalytics | null>(null);
  const [severity, setSeverity] = useState("");
  const [safetyStatus, setSafetyStatus] = useState("");
  const [exporting, setExporting] = useState<string | null>(null);

  useEffect(() => {
    api.overview().then(setOverview);
  }, []);

  const handleExport = async (fmt: "csv" | "pdf") => {
    setExporting(fmt);
    try {
      await api.exportReport(fmt, severity || undefined, safetyStatus || undefined);
      pushToast(`Downloaded ${fmt.toUpperCase()} compliance report (PII masked)`, "success");
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Export failed", "error");
    } finally {
      setExporting(null);
    }
  };

  if (!overview) return <LoadingState label="Preparing compliance report preview..." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <FileBarChart className="h-6 w-6 text-primary" />
          Compliance Reports &amp; Exports
        </h1>
        <p className="text-sm text-muted-foreground">
          Generate masked CSV and PDF audit reports scoped strictly to your tenant
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Export Filters &amp; Download</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-4">
          <div>
            <label className="text-xs text-muted-foreground block mb-1">Safety Status</label>
            <Select value={safetyStatus} onChange={(e) => setSafetyStatus(e.target.value)}>
              <option value="">All Statuses</option>
              <option value="unsafe">Unsafe</option>
              <option value="needs_review">Needs Review</option>
              <option value="safe">Safe</option>
            </Select>
          </div>
          <div>
            <label className="text-xs text-muted-foreground block mb-1">Severity</label>
            <Select value={severity} onChange={(e) => setSeverity(e.target.value)}>
              <option value="">All Severities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </Select>
          </div>
          <Button onClick={() => handleExport("csv")} disabled={exporting !== null}>
            <Download className="h-4 w-4" />
            {exporting === "csv" ? "Generating CSV..." : "Export Masked CSV"}
          </Button>
          <Button variant="secondary" onClick={() => handleExport("pdf")} disabled={exporting !== null}>
            <Download className="h-4 w-4" />
            {exporting === "pdf" ? "Generating PDF..." : "Export Audit PDF"}
          </Button>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Card className="relative overflow-hidden">
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-violet-500 to-cyan-400" />
          <CardContent className="p-5">
            <div className="text-xs font-medium text-muted-foreground">Total Audited Calls</div>
            <div className="font-display text-3xl font-extrabold tabular-nums mt-1.5">{overview.total_calls}</div>
          </CardContent>
        </Card>
        <Card className="relative overflow-hidden">
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-emerald-500 to-teal-400" />
          <CardContent className="p-5">
            <div className="text-xs font-medium text-muted-foreground">Total Findings (PII Redacted)</div>
            <div className="font-display text-3xl font-extrabold tabular-nums mt-1.5">{overview.total_findings}</div>
          </CardContent>
        </Card>
        <Card className="relative overflow-hidden">
          <div className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-amber-400 to-orange-500" />
          <CardContent className="p-5">
            <div className="text-xs font-medium text-muted-foreground">Avg Processing Latency</div>
            <div className="font-display text-3xl font-extrabold tabular-nums mt-1.5">{overview.latency.avg_ms} ms</div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
