import { useEffect, useState } from "react";
import { FlaskConical, Play } from "lucide-react";
import { api, EvaluationRunResult } from "../lib/api";
import { usePermission } from "../lib/auth";
import { useToast } from "../lib/toast";
import { formatCategory } from "../lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle } from "../components/ui/primitives";
import { LoadingState } from "../components/EmptyState";

export function EvaluationLabPage() {
  const { pushToast } = useToast();
  const canRun = usePermission("evaluation:run");

  const [cases, setCases] = useState<Awaited<ReturnType<typeof api.listEvalCases>>>([]);
  const [report, setReport] = useState<EvaluationRunResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    api
      .listEvalCases()
      .then(setCases)
      .finally(() => setLoading(false));
  }, []);

  const handleRun = async () => {
    setRunning(true);
    try {
      const res = await api.runEvaluation();
      setReport(res);
      pushToast(`Evaluated ${res.total_cases} cases — F1 ${(res.f1 * 100).toFixed(1)}%`, "success");
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Evaluation failed", "error");
    } finally {
      setRunning(false);
    }
  };

  if (loading) return <LoadingState label="Loading evaluation dataset..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <FlaskConical className="h-6 w-6 text-primary" />
            Evaluation Lab
          </h1>
          <p className="text-sm text-muted-foreground">
            Benchmark detection precision, recall, F1, confusion matrix, and FP/FN cases against {cases.length} labelled synthetic test cases
          </p>
        </div>
        {canRun ? (
          <Button onClick={handleRun} disabled={running}>
            <Play className="h-4 w-4" />
            {running ? "Running Evaluation..." : "Run Evaluation Suite"}
          </Button>
        ) : (
          <span className="text-xs px-3 py-1.5 rounded-lg border border-border bg-muted/40 text-muted-foreground">
            Read-only (`evaluation:run` requires Analyst or Admin)
          </span>
        )}
      </div>

      {report && (
        <>
          {/* Headline Metrics */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-muted-foreground">Precision</div>
                <div className="text-2xl font-bold text-emerald-400 mt-1">{(report.precision * 100).toFixed(1)}%</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-muted-foreground">Recall</div>
                <div className="text-2xl font-bold text-sky-400 mt-1">{(report.recall * 100).toFixed(1)}%</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-muted-foreground">F1 Score</div>
                <div className="text-2xl font-bold text-primary mt-1">{(report.f1 * 100).toFixed(1)}%</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="p-4">
                <div className="text-xs text-muted-foreground">Accuracy</div>
                <div className="text-2xl font-bold mt-1">{(report.accuracy * 100).toFixed(1)}%</div>
              </CardContent>
            </Card>
          </div>

          {/* Confusion Matrix & Per-Category Metrics */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <Card>
              <CardHeader>
                <CardTitle>Confusion Matrix ({report.total_cases} cases)</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-2 gap-3 text-center">
                  <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-4">
                    <div className="text-xs text-emerald-300">True Positive (TP)</div>
                    <div className="text-2xl font-bold mt-1">{report.confusion_matrix.tp}</div>
                  </div>
                  <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4">
                    <div className="text-xs text-amber-300">False Positive (FP)</div>
                    <div className="text-2xl font-bold mt-1">{report.confusion_matrix.fp}</div>
                  </div>
                  <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-4">
                    <div className="text-xs text-rose-300">False Negative (FN)</div>
                    <div className="text-2xl font-bold mt-1">{report.confusion_matrix.fn}</div>
                  </div>
                  <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 p-4">
                    <div className="text-xs text-sky-300">True Negative (TN)</div>
                    <div className="text-2xl font-bold mt-1">{report.confusion_matrix.tn}</div>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Per-Category Precision / Recall / F1</CardTitle>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-border text-left text-muted-foreground">
                      <th className="py-2 pr-3">Category</th>
                      <th className="py-2 pr-3">Support</th>
                      <th className="py-2 pr-3">TP / FP / FN</th>
                      <th className="py-2 pr-3">Precision</th>
                      <th className="py-2 pr-3">Recall</th>
                      <th className="py-2">F1</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {report.category_metrics.map((m) => (
                      <tr key={m.category}>
                        <td className="py-2 pr-3 font-medium">{formatCategory(m.category)}</td>
                        <td className="py-2 pr-3">{m.support}</td>
                        <td className="py-2 pr-3 font-mono">
                          {m.tp} / {m.fp} / {m.fn}
                        </td>
                        <td className="py-2 pr-3">{(m.precision * 100).toFixed(1)}%</td>
                        <td className="py-2 pr-3">{(m.recall * 100).toFixed(1)}%</td>
                        <td className="py-2 font-semibold">{(m.f1 * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          </div>

          {/* FP / FN Analysis */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card>
              <CardHeader>
                <CardTitle>False Positives ({report.false_positives.length})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {report.false_positives.length === 0 ? (
                  <p className="text-muted-foreground">Zero false positives on current labelled benchmark.</p>
                ) : (
                  report.false_positives.map((fp) => (
                    <div key={fp.case_id} className="rounded-lg border border-amber-500/30 p-3">
                      <div className="font-semibold">{fp.name}</div>
                      <div className="text-muted-foreground mt-1">{fp.explanation}</div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>False Negatives ({report.false_negatives.length})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2 text-xs">
                {report.false_negatives.length === 0 ? (
                  <p className="text-muted-foreground">Zero false negatives on current labelled benchmark.</p>
                ) : (
                  report.false_negatives.map((fn) => (
                    <div key={fn.case_id} className="rounded-lg border border-rose-500/30 p-3">
                      <div className="font-semibold">{fn.name}</div>
                      <div className="text-muted-foreground mt-1">
                        Expected {fn.expected_categories.join(", ")} — {fn.explanation}
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}

      {/* Dataset List */}
      <Card>
        <CardHeader>
          <CardTitle>Labelled Synthetic Test Cases ({cases.length})</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-border text-left text-muted-foreground">
                <th className="py-2 pr-3">Case Name</th>
                <th className="py-2 pr-3">Target Category</th>
                <th className="py-2 pr-3">Ground Truth</th>
                <th className="py-2">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {cases.map((c) => (
                <tr key={c.id}>
                  <td className="py-2.5 pr-3 font-medium">{c.name}</td>
                  <td className="py-2.5 pr-3">{formatCategory(c.category)}</td>
                  <td className="py-2.5 pr-3">
                    {c.expected_unsafe ? (
                      <Badge className="border-rose-500/40 bg-rose-500/15 text-rose-400">Unsafe</Badge>
                    ) : (
                      <Badge className="border-emerald-500/40 bg-emerald-500/15 text-emerald-400">Safe</Badge>
                    )}
                  </td>
                  <td className="py-2.5 text-muted-foreground">{c.notes || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
