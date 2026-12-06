import React, { createContext, useContext, useEffect, useMemo, useState } from "react";
import { api, TenantInfo, UserInfo } from "./api";

export const ROLE_PERMISSION_FALLBACK: Record<string, string[]> = {
  viewer: [
    "alerts:read",
    "audit:read",
    "calls:read",
    "evaluation:read",
    "governance:read",
    "overview:read",
    "policies:read",
    "reports:export",
    "settings:read",
  ],
  analyst: [
    "agents:create",
    "alerts:read",
    "alerts:triage",
    "audit:read",
    "calls:analyze",
    "calls:ingest",
    "calls:read",
    "calls:simulate",
    "evaluation:read",
    "evaluation:run",
    "governance:contain",
    "governance:read",
    "governance:verify",
    "overview:read",
    "policies:read",
    "reports:export",
    "settings:read",
  ],
  admin: [
    "agents:create",
    "alerts:read",
    "alerts:triage",
    "api_keys:manage",
    "audit:read",
    "calls:analyze",
    "calls:ingest",
    "calls:read",
    "calls:simulate",
    "evaluation:read",
    "evaluation:run",
    "governance:contain",
    "governance:read",
    "governance:verify",
    "overview:read",
    "policies:read",
    "policies:write",
    "reports:export",
    "settings:read",
    "users:manage",
  ],
};

export function resolvePermissions(role?: string | null, explicit?: string[]): string[] {
  if (explicit && explicit.length > 0) return explicit;
  if (!role) return [];
  return ROLE_PERMISSION_FALLBACK[role.toLowerCase()] ?? [];
}

interface AuthContextValue {
  user: UserInfo | null;
  tenant: TenantInfo | null;
  permissions: string[];
  hasPermission: (permission: string) => boolean;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  refresh: () => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserInfo | null>(null);
  const [tenant, setTenant] = useState<TenantInfo | null>(null);
  const [explicitPermissions, setExplicitPermissions] = useState<string[] | undefined>(undefined);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    const token = localStorage.getItem("vg_token");
    const refreshTok = localStorage.getItem("vg_refresh_token");
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .me()
      .then((res) => {
        setUser(res.user);
        setTenant(res.tenant);
        setExplicitPermissions(res.permissions);
      })
      .catch(async () => {
        if (refreshTok) {
          try {
            const refreshed = await api.refreshSession(refreshTok);
            localStorage.setItem("vg_token", refreshed.access_token);
            if (refreshed.refresh_token) localStorage.setItem("vg_refresh_token", refreshed.refresh_token);
            setUser(refreshed.user);
            setTenant(refreshed.tenant);
            setExplicitPermissions(refreshed.permissions);
            return;
          } catch {
            // fallback to clear
          }
        }
        localStorage.removeItem("vg_token");
        localStorage.removeItem("vg_refresh_token");
      })
      .finally(() => setLoading(false));
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.login(email, password);
    localStorage.setItem("vg_token", res.access_token);
    if (res.refresh_token) {
      localStorage.setItem("vg_refresh_token", res.refresh_token);
    }
    setUser(res.user);
    setTenant(res.tenant);
    setExplicitPermissions(res.permissions);
  };

  const refresh = async () => {
    const rt = localStorage.getItem("vg_refresh_token");
    if (!rt) throw new Error("No refresh token available");
    const res = await api.refreshSession(rt);
    localStorage.setItem("vg_token", res.access_token);
    if (res.refresh_token) {
      localStorage.setItem("vg_refresh_token", res.refresh_token);
    }
    setUser(res.user);
    setTenant(res.tenant);
    setExplicitPermissions(res.permissions);
  };

  const logout = () => {
    api.logoutSession().catch(() => undefined);
    localStorage.removeItem("vg_token");
    localStorage.removeItem("vg_refresh_token");
    setUser(null);
    setTenant(null);
    setExplicitPermissions(undefined);
  };

  const permissions = useMemo(
    () => resolvePermissions(user?.role, explicitPermissions),
    [user?.role, explicitPermissions]
  );

  const hasPermission = (permission: string) => permissions.includes(permission);

  return (
    <AuthContext.Provider value={{ user, tenant, permissions, hasPermission, loading, login, refresh, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

export function usePermission(permission: string): boolean {
  const auth = useAuth();
  if (typeof auth.hasPermission === "function") {
    return auth.hasPermission(permission);
  }
  return resolvePermissions(auth.user?.role, auth.permissions).includes(permission);
}
