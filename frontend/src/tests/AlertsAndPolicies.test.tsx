import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { PoliciesPage } from "../pages/PoliciesPage";
import { ToastProvider } from "../lib/toast";
import { api } from "../lib/api";

vi.mock("../lib/auth", async () => {
  const actual = await vi.importActual<typeof import("../lib/auth")>("../lib/auth");
  const perms = actual.ROLE_PERMISSION_FALLBACK.admin;
  return {
    ...actual,
    useAuth: () => ({
      user: {
        id: "u1",
        tenant_id: "t1",
        email: "admin@voiceguard.demo",
        full_name: "Alex Mercer",
        role: "admin",
        is_active: true,
        created_at: "2026-12-05T00:00:00Z",
      },
      tenant: null,
      permissions: perms,
      hasPermission: (perm: string) => perms.includes(perm),
      loading: false,
      login: vi.fn(),
      refresh: vi.fn(),
      logout: vi.fn(),
    }),
    usePermission: (perm: string) => perms.includes(perm),
  };
});

describe("PoliciesPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders tenant policies and allows admin to toggle enabled state", async () => {
    vi.spyOn(api, "listPolicies").mockResolvedValue([
      {
        id: "pol-1",
        tenant_id: "t1",
        code: "POL-PII-001",
        name: "PII & Sensitive Identifier Redaction",
        description: "Detects synthetic PII",
        category: "pii_disclosure",
        severity: "critical",
        threshold: 0.55,
        enabled: true,
        config_json: {},
        created_at: "2026-12-05T00:00:00Z",
        updated_at: "2026-12-05T00:00:00Z",
      },
    ]);
    const updateSpy = vi.spyOn(api, "updatePolicy").mockResolvedValue({
      id: "pol-1",
      tenant_id: "t1",
      code: "POL-PII-001",
      name: "PII & Sensitive Identifier Redaction",
      description: "Detects synthetic PII",
      category: "pii_disclosure",
      severity: "critical",
      threshold: 0.55,
      enabled: false,
      config_json: {},
      created_at: "2026-12-05T00:00:00Z",
      updated_at: "2026-12-05T00:00:00Z",
    });

    render(
      <ToastProvider>
        <MemoryRouter>
          <PoliciesPage />
        </MemoryRouter>
      </ToastProvider>
    );

    await waitFor(() => expect(screen.getByText("POL-PII-001")).toBeInTheDocument());
    const toggleBtn = screen.getByRole("button", { name: "Enabled" });
    await userEvent.click(toggleBtn);
    expect(updateSpy).toHaveBeenCalledWith("pol-1", { enabled: false });
    await waitFor(() => expect(screen.getByRole("button", { name: "Disabled" })).toBeInTheDocument());
  });
});
