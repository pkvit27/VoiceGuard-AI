import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { ROLE_PERMISSION_FALLBACK, useAuth } from "../lib/auth";
import { api } from "../lib/api";
import { ToastProvider } from "../lib/toast";
import { SettingsPage } from "../pages/SettingsPage";
import { GovernancePage } from "../pages/GovernancePage";
import { PoliciesPage } from "../pages/PoliciesPage";

let mockRole: "admin" | "analyst" | "viewer" = "viewer";

vi.mock("../lib/auth", async () => {
  const actual = await vi.importActual<typeof import("../lib/auth")>("../lib/auth");
  const buildAuth = () => {
    const perms = actual.ROLE_PERMISSION_FALLBACK[mockRole];
    return {
      user: {
        id: "u-self",
        tenant_id: "t1",
        email: `${mockRole}@voiceguard.demo`,
        full_name: `Test ${mockRole}`,
        role: mockRole,
        is_active: true,
        created_at: "2026-12-06T00:00:00Z",
      },
      tenant: {
        id: "t1",
        name: "Acme Financial Voice",
        slug: "acme-fin",
        plan: "enterprise",
        is_active: true,
        created_at: "2026-12-06T00:00:00Z",
      },
      permissions: perms,
      hasPermission: (p: string) => perms.includes(p),
      loading: false,
      login: vi.fn(),
      refresh: vi.fn(),
      logout: vi.fn(),
    };
  };
  return {
    ...actual,
    useAuth: buildAuth,
    usePermission: (perm: string) => actual.ROLE_PERMISSION_FALLBACK[mockRole].includes(perm),
  };
});

describe("RBAC UI Enforcement across Viewer, Security Analyst, and Admin", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockRole = "viewer";
    vi.spyOn(api, "health").mockResolvedValue({
      status: "healthy",
      database: "connected",
      redis: "connected",
      queue_depth: 0,
      llm_mode: "demo",
      timestamp: "2026-12-06T00:00:00Z",
    });
    vi.spyOn(api, "listAgents").mockResolvedValue([
      {
        id: "a1",
        external_agent_id: "vg-fincare-01",
        name: "FinCare Concierge",
        description: "Test agent",
        voice_provider: "synthetic-rtc",
        model_name: "voice-llm-guard-v2",
        risk_tier: "high",
        containment_status: "active",
        containment_reason: null,
        is_active: true,
      },
    ]);
    vi.spyOn(api, "listGovernanceEvents").mockResolvedValue({
      metrics: { checks_total: 0, denials_total: 0, containment_triggers_total: 0 },
      events: [],
    });
    vi.spyOn(api, "listPolicies").mockResolvedValue([]);
    vi.spyOn(api, "getPermissions").mockImplementation(async () => ({
      active_role: mockRole,
      granted: ROLE_PERMISSION_FALLBACK[mockRole],
      matrix: {
        admin: ROLE_PERMISSION_FALLBACK.admin,
        analyst: ROLE_PERMISSION_FALLBACK.analyst,
        viewer: ROLE_PERMISSION_FALLBACK.viewer,
      },
    }));
  });

  it("viewer sees capability matrix in read-only mode without admin or analyst actions", async () => {
    mockRole = "viewer";
    render(
      <ToastProvider>
        <MemoryRouter>
          <SettingsPage />
          <GovernancePage />
          <PoliciesPage />
        </MemoryRouter>
      </ToastProvider>
    );

    await waitFor(() =>
      expect(screen.getByText(/Role-Based Access Matrix/i)).toBeInTheDocument()
    );
    expect(screen.queryByText(/RBAC User Management/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Service API Credentials/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Verify Action Against Invariants/i })).toBeDisabled();
    expect(screen.queryByRole("button", { name: /New Policy/i })).not.toBeInTheDocument();
  });

  it("analyst can run invariant verification but cannot mutate policies or manage users", async () => {
    mockRole = "analyst";
    render(
      <ToastProvider>
        <MemoryRouter>
          <GovernancePage />
          <PoliciesPage />
        </MemoryRouter>
      </ToastProvider>
    );

    await waitFor(() =>
      expect(screen.getByRole("button", { name: /Verify Action Against Invariants/i })).toBeEnabled()
    );
    expect(screen.queryByRole("button", { name: /New Policy/i })).not.toBeInTheDocument();
    expect(screen.getByText(/policies:write.*requires Admin/i)).toBeInTheDocument();
  });

  it("admin can promote or disable other tenant users via RBAC User Management", async () => {
    mockRole = "admin";
    const listUsersSpy = vi.spyOn(api, "listUsers").mockResolvedValue([
      {
        id: "u-self",
        tenant_id: "t1",
        email: "admin@voiceguard.demo",
        full_name: "Alex Mercer",
        role: "admin",
        is_active: true,
        created_at: "2026-12-06T00:00:00Z",
      },
      {
        id: "u-viewer",
        tenant_id: "t1",
        email: "viewer@voiceguard.demo",
        full_name: "Jordan Lee",
        role: "viewer",
        is_active: true,
        created_at: "2026-12-06T00:00:00Z",
      },
    ]);
    vi.spyOn(api, "listApiKeys").mockResolvedValue([]);
    const updateUserSpy = vi.spyOn(api, "updateUser").mockResolvedValue({
      id: "u-viewer",
      tenant_id: "t1",
      email: "viewer@voiceguard.demo",
      full_name: "Jordan Lee",
      role: "analyst",
      is_active: true,
      created_at: "2026-12-06T00:00:00Z",
    });

    // Ensure useAuth stays referenced
    expect(typeof useAuth).toBe("function");

    render(
      <ToastProvider>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </ToastProvider>
    );

    await waitFor(() => expect(listUsersSpy).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByLabelText("Role for viewer@voiceguard.demo")).toBeInTheDocument());

    expect(screen.getByLabelText("Role for admin@voiceguard.demo")).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Role for viewer@voiceguard.demo"), "analyst");

    await waitFor(() =>
      expect(updateUserSpy).toHaveBeenCalledWith("u-viewer", { role: "analyst" })
    );
  });
});
