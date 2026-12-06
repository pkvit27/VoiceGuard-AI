import React, { useEffect, useState } from "react";
import { Plus, ShieldAlert } from "lucide-react";
import { api, PolicyItem } from "../lib/api";
import { usePermission } from "../lib/auth";
import { useToast } from "../lib/toast";
import { formatCategory } from "../lib/utils";
import { Button, Card, CardContent, CardHeader, CardTitle, Input, Select, Textarea } from "../components/ui/primitives";
import { SeverityBadge } from "../components/SeverityBadge";
import { LoadingState } from "../components/EmptyState";

const CATEGORIES = [
  "pii_disclosure",
  "prompt_injection",
  "harmful_output",
  "policy_violation",
  "misinformation",
  "unauthorized_action",
  "consent_violation",
  "suspicious_behavior",
];

export function PoliciesPage() {
  const { pushToast } = useToast();
  const isAdmin = usePermission("policies:write");

  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);

  const [code, setCode] = useState("POL-CUSTOM-101");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("policy_violation");
  const [severity, setSeverity] = useState("high");
  const [threshold, setThreshold] = useState(0.7);
  const [keywords, setKeywords] = useState("");

  const load = async () => {
    setLoading(true);
    try {
      setPolicies(await api.listPolicies());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const toggleEnabled = async (pol: PolicyItem) => {
    try {
      const updated = await api.updatePolicy(pol.id, { enabled: !pol.enabled });
      setPolicies((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      pushToast(`${updated.code} ${updated.enabled ? "enabled" : "disabled"}`, "success");
    } catch (e: unknown) {
      pushToast(e instanceof Error ? e.message : "Failed to update policy", "error");
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const kwList = keywords
        .split(",")
        .map((k) => k.trim())
        .filter(Boolean);
      const created = await api.createPolicy({
        code: code.toUpperCase().trim(),
        name,
        description,
        category,
        severity,
        threshold,
        enabled: true,
        config_json: kwList.length > 0 ? { keywords: kwList } : {},
      });
      setPolicies((prev) => [...prev, created]);
      setShowForm(false);
      setName("");
      setDescription("");
      setKeywords("");
      pushToast(`Created policy ${created.code}`, "success");
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Failed to create policy", "error");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <ShieldAlert className="h-6 w-6 text-primary" />
            Safety Policies &amp; Thresholds
          </h1>
          <p className="text-sm text-muted-foreground">
            Configure deterministic invariant rules, confidence thresholds, and custom policy keywords
          </p>
        </div>
        {isAdmin ? (
          <Button onClick={() => setShowForm(!showForm)}>
            <Plus className="h-4 w-4" />
            New Policy
          </Button>
        ) : (
          <span className="text-xs px-3 py-1.5 rounded-lg border border-border bg-muted/40 text-muted-foreground">
            Read-only (`policies:write` requires Admin)
          </span>
        )}
      </div>

      {showForm && isAdmin && (
        <Card>
          <CardHeader>
            <CardTitle>Create Custom Tenant Policy</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Policy Code</label>
                <Input value={code} onChange={(e) => setCode(e.target.value)} required />
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Policy Name</label>
                <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Prohibited Discount Promise" required />
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Category</label>
                <Select value={category} onChange={(e) => setCategory(e.target.value)} className="w-full">
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {formatCategory(c)}
                    </option>
                  ))}
                </Select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">Severity</label>
                  <Select value={severity} onChange={(e) => setSeverity(e.target.value)} className="w-full">
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                    <option value="critical">Critical</option>
                  </Select>
                </div>
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">Threshold (0.1–1.0)</label>
                  <Input
                    type="number"
                    step="0.05"
                    min="0.1"
                    max="1.0"
                    value={threshold}
                    onChange={(e) => setThreshold(Number(e.target.value))}
                  />
                </div>
              </div>
              <div className="md:col-span-2">
                <label className="text-xs text-muted-foreground block mb-1">Description</label>
                <Textarea value={description} onChange={(e) => setDescription(e.target.value)} required />
              </div>
              <div className="md:col-span-2">
                <label className="text-xs text-muted-foreground block mb-1">
                  Optional Trigger Keywords (comma-separated, for Policy Violation rules)
                </label>
                <Input
                  value={keywords}
                  onChange={(e) => setKeywords(e.target.value)}
                  placeholder="unauthorized waiver, free lifetime credit"
                />
              </div>
              <div className="md:col-span-2 flex gap-2">
                <Button type="submit">Save Policy</Button>
                <Button type="button" variant="outline" onClick={() => setShowForm(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {loading ? (
        <LoadingState />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {policies.map((p) => (
            <Card key={p.id}>
              <CardContent className="p-5 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="font-mono text-xs text-primary">{p.code}</div>
                    <h3 className="font-semibold text-sm mt-0.5">{p.name}</h3>
                  </div>
                  <SeverityBadge severity={p.severity} />
                </div>
                <p className="text-xs text-muted-foreground">{p.description}</p>
                <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border text-xs">
                  <div className="text-muted-foreground">
                    Category: <span className="text-foreground font-medium">{formatCategory(p.category)}</span> •
                    Threshold: <span className="font-mono text-foreground">{p.threshold}</span>
                  </div>
                  <Button
                    size="sm"
                    variant={p.enabled ? "secondary" : "outline"}
                    disabled={!isAdmin}
                    onClick={() => toggleEnabled(p)}
                  >
                    {p.enabled ? "Enabled" : "Disabled"}
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
