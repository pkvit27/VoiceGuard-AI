import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Copy,
  KeyRound,
  Lock,
  RefreshCw,
  Settings as SettingsIcon,
  ShieldCheck,
  Trash2,
  UserPlus,
} from "lucide-react";
import { api, PermissionMatrixResponse, UserInfo } from "../lib/api";
import { ROLE_PERMISSION_FALLBACK, useAuth, usePermission } from "../lib/auth";
import { useToast } from "../lib/toast";
import { formatUtc } from "../lib/utils";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input, Select } from "../components/ui/primitives";
import { LoadingState } from "../components/EmptyState";

export function SettingsPage() {
  const { user, tenant, refresh } = useAuth();
  const { pushToast } = useToast();
  const canManageUsers = usePermission("users:manage");
  const canManageApiKeys = usePermission("api_keys:manage");
  const canContainAgents = usePermission("governance:contain");

  const [health, setHealth] = useState<Awaited<ReturnType<typeof api.health>> | null>(null);
  const [agents, setAgents] = useState<Awaited<ReturnType<typeof api.listAgents>>>([]);
  const [users, setUsers] = useState<UserInfo[]>([]);
  const [apiKeys, setApiKeys] = useState<Awaited<ReturnType<typeof api.listApiKeys>>>([]);
  const [permMatrix, setPermMatrix] = useState<PermissionMatrixResponse | null>(null);
  const [updatingUserId, setUpdatingUserId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // Create user state
  const [newEmail, setNewEmail] = useState("");
  const [newName, setNewName] = useState("");
  const [newPass, setNewPass] = useState("");
  const [newRole, setNewRole] = useState("analyst");

  // Create API key state
  const [keyName, setKeyName] = useState("");
  const [keyRole, setKeyRole] = useState("analyst");
  const [keyDays, setKeyDays] = useState(90);
  const [revealedKey, setRevealedKey] = useState<string | null>(null);

  // Change password state
  const [currPass, setCurrPass] = useState("");
  const [nextPass, setNextPass] = useState("");
  const [rotating, setRotating] = useState(false);

  useEffect(() => {
    const tasks: Promise<unknown>[] = [
      api.health().then(setHealth),
      api.listAgents().then(setAgents),
      typeof api.getPermissions === "function"
        ? api.getPermissions().then(setPermMatrix).catch(() => null)
        : Promise.resolve(null),
    ];
    if (canManageUsers) {
      tasks.push(api.listUsers().then(setUsers));
    }
    if (canManageApiKeys) {
      tasks.push(api.listApiKeys().then(setApiKeys));
    }
    Promise.all(tasks).finally(() => setLoading(false));
  }, [canManageUsers, canManageApiKeys]);

  const handleUpdateUser = async (
    target: UserInfo,
    patch: { role?: "admin" | "analyst" | "viewer"; is_active?: boolean }
  ) => {
    setUpdatingUserId(target.id);
    try {
      const updated = await api.updateUser(target.id, patch);
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      pushToast(
        `Updated ${updated.email}: role=${updated.role.toUpperCase()}, status=${updated.is_active ? "Active" : "Disabled"}`,
        "success"
      );
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Failed to update user", "error");
    } finally {
      setUpdatingUserId(null);
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await api.createUser({
        email: newEmail,
        full_name: newName,
        password: newPass,
        role: newRole,
      });
      setUsers((prev) => [...prev, created]);
      setNewEmail("");
      setNewName("");
      setNewPass("");
      pushToast(`Created user ${created.email} (${created.role})`, "success");
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Failed to create user", "error");
    }
  };

  const handleCreateApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await api.createApiKey({
        name: keyName,
        role: keyRole,
        expires_in_days: keyDays,
      });
      setRevealedKey(created.secret_key);
      setApiKeys((prev) => [created, ...prev]);
      setKeyName("");
      pushToast(`Issued scoped API key '${created.name}'`, "success");
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Failed to issue API key", "error");
    }
  };

  const handleRevokeKey = async (id: string) => {
    try {
      await api.revokeApiKey(id);
      setApiKeys((prev) => prev.map((k) => (k.id === id ? { ...k, is_active: false } : k)));
      pushToast("API key revoked immediately", "info");
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Failed to revoke API key", "error");
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.changePassword(currPass, nextPass);
      setCurrPass("");
      setNextPass("");
      pushToast("Password updated cleanly", "success");
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Password change failed", "error");
    }
  };

  const handleRefreshToken = async () => {
    setRotating(true);
    try {
      await refresh();
      pushToast("Session JWT & refresh token rotated", "success");
    } catch (err: unknown) {
      pushToast(err instanceof Error ? err.message : "Session refresh failed", "error");
    } finally {
      setRotating(false);
    }
  };

  if (loading) return <LoadingState label="Loading credentials & tenant settings..." />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2.5">
          <SettingsIcon className="h-6 w-6 text-primary" />
          Credentials, Security &amp; Tenant Settings
        </h1>
        <p className="text-sm text-muted-foreground">
          Manage scoped X-API-Key credentials, JWT session rotation, password security, RBAC users, and agent containment
        </p>
      </div>

      {/* Infrastructure & Session Security */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card>
          <CardHeader>
            <CardTitle>Tenant &amp; Infrastructure Status</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2.5 text-sm">
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Tenant Name</span>
              <span className="font-medium">{tenant?.name}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Tenant ID</span>
              <span className="font-mono text-xs">{tenant?.id}</span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Database</span>
              <Badge className="border-emerald-500/40 bg-emerald-500/15 text-emerald-400">
                {health?.database || "unknown"}
              </Badge>
            </div>
            <div className="flex justify-between py-1.5 border-b border-border">
              <span className="text-muted-foreground">Redis Queue</span>
              <Badge className="border-sky-500/40 bg-sky-500/15 text-sky-400">
                {health?.redis || "unknown"} (depth: {health?.queue_depth ?? 0})
              </Badge>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-muted-foreground">LLM Contextual Mode</span>
              <Badge className="border-primary/40 bg-primary/15 text-primary">
                {health?.llm_mode || "demo"}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-primary" />
              Session Rotation &amp; Password Security
            </CardTitle>
            <Button size="sm" variant="outline" onClick={handleRefreshToken} disabled={rotating}>
              <RefreshCw className={`h-3.5 w-3.5 ${rotating ? "animate-spin" : ""}`} />
              Rotate JWT
            </Button>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleChangePassword} className="space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">Current Password</label>
                  <Input
                    type="password"
                    value={currPass}
                    onChange={(e) => setCurrPass(e.target.value)}
                    required
                  />
                </div>
                <div>
                  <label className="text-xs text-muted-foreground block mb-1">New Password (8+ chars)</label>
                  <Input
                    type="password"
                    value={nextPass}
                    onChange={(e) => setNextPass(e.target.value)}
                    minLength={8}
                    required
                  />
                </div>
              </div>
              <Button type="submit" size="sm">
                Update Password
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      {/* Scoped API Keys (Admin) */}
      {canManageApiKeys && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-primary" />
              Service API Credentials (<code className="rounded bg-muted px-1.5 py-0.5 text-xs font-mono">X-API-Key</code> — SHA-256 Hashed)
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            {revealedKey && (
              <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3.5 space-y-1.5">
                <div className="text-xs font-semibold text-emerald-300">
                  Copy your new API key now — it will never be shown again:
                </div>
                <div className="flex items-center gap-2">
                  <code className="flex-1 rounded bg-background/80 px-3 py-1.5 text-xs font-mono break-all">
                    {revealedKey}
                  </code>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      navigator.clipboard?.writeText(revealedKey);
                      pushToast("API key copied to clipboard", "success");
                    }}
                  >
                    <Copy className="h-3.5 w-3.5" />
                    Copy
                  </Button>
                </div>
              </div>
            )}

            <form onSubmit={handleCreateApiKey} className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Credential Name</label>
                <Input
                  value={keyName}
                  onChange={(e) => setKeyName(e.target.value)}
                  placeholder="e.g. prod-voice-gateway"
                  required
                />
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Scoped RBAC Role</label>
                <Select value={keyRole} onChange={(e) => setKeyRole(e.target.value)} className="w-full">
                  <option value="analyst">Analyst (Ingest + Governance)</option>
                  <option value="viewer">Viewer (Read-Only)</option>
                  <option value="admin">Admin (Full Access)</option>
                </Select>
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Expires (Days)</label>
                <Input
                  type="number"
                  min={1}
                  max={365}
                  value={keyDays}
                  onChange={(e) => setKeyDays(Number(e.target.value) || 90)}
                />
              </div>
              <Button type="submit">
                <KeyRound className="h-4 w-4" />
                Issue API Key
              </Button>
            </form>

            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-border text-left text-muted-foreground">
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Prefix</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Expires (UTC)</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {apiKeys.map((k) => (
                    <tr key={k.id}>
                      <td className="py-2.5 pr-3 font-medium">{k.name}</td>
                      <td className="py-2.5 pr-3 font-mono">{k.key_prefix}…</td>
                      <td className="py-2.5 pr-3 uppercase font-semibold text-primary">{k.role}</td>
                      <td className="py-2.5 pr-3">
                        <Badge
                          className={
                            k.is_active
                              ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-400"
                              : "border-rose-500/40 bg-rose-500/15 text-rose-400"
                          }
                        >
                          {k.is_active ? "Active" : "Revoked"}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-3 text-muted-foreground">{formatUtc(k.expires_at)}</td>
                      <td className="py-2.5">
                        {k.is_active && (
                          <Button size="sm" variant="destructive" onClick={() => handleRevokeKey(k.id)}>
                            <Trash2 className="h-3 w-3" />
                            Revoke
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Registered Voice Agents */}
      <Card>
        <CardHeader>
          <CardTitle>Registered Voice Agents &amp; Containment ({agents.length})</CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {agents.map((a) => (
            <div key={a.id} className="rounded-xl border border-border p-3.5 text-xs space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-sm">{a.name}</span>
                <div className="flex items-center gap-1.5">
                  <Badge className="uppercase">{a.risk_tier}</Badge>
                  <Badge
                    className={
                      a.containment_status === "quarantined"
                        ? "border-rose-500/40 bg-rose-500/15 text-rose-400 uppercase"
                        : a.containment_status === "restricted"
                        ? "border-amber-500/40 bg-amber-500/15 text-amber-400 uppercase"
                        : "border-emerald-500/40 bg-emerald-500/15 text-emerald-400 uppercase"
                    }
                  >
                    {a.containment_status || "active"}
                  </Badge>
                </div>
              </div>
              <div className="font-mono text-muted-foreground">
                {a.external_agent_id} • {a.model_name}
              </div>
              {a.containment_reason && (
                <div className="text-[11px] text-rose-400">{a.containment_reason}</div>
              )}
              {canContainAgents && (
                <div className="flex gap-2 pt-1">
                  {a.containment_status !== "quarantined" ? (
                    <Button
                      size="sm"
                      variant="destructive"
                      onClick={async () => {
                        const updated = await api.updateAgentContainment(
                          a.id,
                          "quarantined",
                          "Manual kill-switch containment triggered from Console"
                        );
                        setAgents((prev) =>
                          prev.map((item) => (item.id === a.id ? { ...item, ...updated } : item))
                        );
                        pushToast(`Quarantined ${a.external_agent_id}`, "info");
                      }}
                    >
                      Quarantine Agent
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        const updated = await api.updateAgentContainment(
                          a.id,
                          "active",
                          "Cleared after security review"
                        );
                        setAgents((prev) =>
                          prev.map((item) => (item.id === a.id ? { ...item, ...updated } : item))
                        );
                        pushToast(`Restored ${a.external_agent_id} to active`, "success");
                      }}
                    >
                      Restore Active
                    </Button>
                  )}
                </div>
              )}
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Live RBAC Capability Matrix */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between flex-wrap gap-2">
          <div>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-primary" />
              Role-Based Access Matrix (RBAC Capabilities)
            </CardTitle>
            <p className="text-xs text-muted-foreground mt-1">
              Server-enforced permissions across Admin, Security Analyst, and Viewer roles
            </p>
          </div>
          <Badge className="uppercase border-primary/40 bg-primary/15 text-primary">
            Active Role: {permMatrix?.active_role ?? user?.role ?? "viewer"}
          </Badge>
        </CardHeader>
        <CardContent>
          {(() => {
            const matrix = permMatrix?.matrix ?? {
              admin: ROLE_PERMISSION_FALLBACK.admin,
              analyst: ROLE_PERMISSION_FALLBACK.analyst,
              viewer: ROLE_PERMISSION_FALLBACK.viewer,
            };
            const rows: Array<{ perm: string; label: string }> = [
              { perm: "overview:read", label: "Overview Analytics & Telemetry" },
              { perm: "calls:read", label: "Call Transcripts & Findings Read" },
              { perm: "calls:simulate", label: "Simulator & Load Benchmarks" },
              { perm: "calls:ingest", label: "Transcript Event Ingestion & Upload" },
              { perm: "calls:analyze", label: "Manual Pipeline Re-Analysis" },
              { perm: "alerts:triage", label: "Alert Triage & Investigation Notes" },
              { perm: "governance:verify", label: "Invariant Action Gate Verification" },
              { perm: "governance:contain", label: "Agent Fleet Kill-Switch Containment" },
              { perm: "evaluation:run", label: "Run Evaluation Suite & Cases" },
              { perm: "policies:write", label: "Create / Modify / Delete Safety Policies" },
              { perm: "users:manage", label: "Create & Update Tenant RBAC Users" },
              { perm: "api_keys:manage", label: "Issue & Revoke Scoped API Keys" },
            ];
            const activeRole = (permMatrix?.active_role ?? user?.role ?? "").toLowerCase();
            return (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-border text-left text-muted-foreground">
                      <th className="py-2 pr-3">Capability</th>
                      <th className={`py-2 px-3 ${activeRole === "admin" ? "text-primary font-bold" : ""}`}>
                        Admin {activeRole === "admin" ? "(You)" : ""}
                      </th>
                      <th className={`py-2 px-3 ${activeRole === "analyst" ? "text-primary font-bold" : ""}`}>
                        Security Analyst {activeRole === "analyst" ? "(You)" : ""}
                      </th>
                      <th className={`py-2 px-3 ${activeRole === "viewer" ? "text-primary font-bold" : ""}`}>
                        Viewer {activeRole === "viewer" ? "(You)" : ""}
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {rows.map((r) => (
                      <tr key={r.perm}>
                        <td className="py-2 pr-3">
                          <div className="font-medium text-foreground">{r.label}</div>
                          <div className="font-mono text-[10px] text-muted-foreground">{r.perm}</div>
                        </td>
                        {(["admin", "analyst", "viewer"] as const).map((roleKey) => {
                          const has = matrix[roleKey]?.includes(r.perm);
                          return (
                            <td
                              key={roleKey}
                              className={`py-2 px-3 ${activeRole === roleKey ? "bg-primary/5" : ""}`}
                            >
                              {has ? (
                                <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                                  <CheckCircle2 className="h-3.5 w-3.5" />
                                  Allowed
                                </span>
                              ) : (
                                <span className="inline-flex items-center gap-1 text-muted-foreground">
                                  <Lock className="h-3 w-3" />
                                  Locked
                                </span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })()}
        </CardContent>
      </Card>

      {/* RBAC Users */}
      {canManageUsers && (
        <Card>
          <CardHeader>
            <CardTitle>RBAC User Management (Admin Only)</CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            <form onSubmit={handleCreateUser} className="grid grid-cols-1 md:grid-cols-5 gap-3 items-end">
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Full Name</label>
                <Input value={newName} onChange={(e) => setNewName(e.target.value)} required />
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Email</label>
                <Input type="email" value={newEmail} onChange={(e) => setNewEmail(e.target.value)} required />
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Password</label>
                <Input type="password" value={newPass} onChange={(e) => setNewPass(e.target.value)} minLength={8} required />
              </div>
              <div>
                <label className="text-xs text-muted-foreground block mb-1">Role</label>
                <Select value={newRole} onChange={(e) => setNewRole(e.target.value)} className="w-full">
                  <option value="viewer">Viewer</option>
                  <option value="analyst">Security Analyst</option>
                  <option value="admin">Admin</option>
                </Select>
              </div>
              <Button type="submit">
                <UserPlus className="h-4 w-4" />
                Add User
              </Button>
            </form>

            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-border text-left text-muted-foreground">
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Email</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {users.map((u) => {
                    const isSelf = u.id === user?.id;
                    const busy = updatingUserId === u.id;
                    return (
                      <tr key={u.id}>
                        <td className="py-2 pr-3 font-medium">
                          {u.full_name} {isSelf && <span className="text-[10px] text-primary">(You)</span>}
                        </td>
                        <td className="py-2 pr-3">{u.email}</td>
                        <td className="py-2 pr-3">
                          <Select
                            aria-label={`Role for ${u.email}`}
                            value={u.role}
                            disabled={isSelf || busy}
                            onChange={(e) =>
                              handleUpdateUser(u, { role: e.target.value as "admin" | "analyst" | "viewer" })
                            }
                            className="h-7 text-xs"
                          >
                            <option value="admin">ADMIN</option>
                            <option value="analyst">ANALYST</option>
                            <option value="viewer">VIEWER</option>
                          </Select>
                        </td>
                        <td className="py-2 pr-3">
                          <Badge
                            className={
                              u.is_active
                                ? "border-emerald-500/40 bg-emerald-500/15 text-emerald-400"
                                : "border-rose-500/40 bg-rose-500/15 text-rose-400"
                            }
                          >
                            {u.is_active ? "Active" : "Disabled"}
                          </Badge>
                        </td>
                        <td className="py-2 text-right">
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={isSelf || busy}
                            onClick={() => handleUpdateUser(u, { is_active: !u.is_active })}
                          >
                            {u.is_active ? "Disable" : "Enable"}
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
