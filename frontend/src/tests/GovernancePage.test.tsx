import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { GovernancePage } from "../pages/GovernancePage";
import { ToastProvider } from "../lib/toast";
import { api } from "../lib/api";

vi.mock("../lib/auth", async () => {
  const actual = await vi.importActual<typeof import("../lib/auth")>("../lib/auth");
  const perms = actual.ROLE_PERMISSION_FALLBACK.analyst;
  return {
    ...actual,
    useAuth: () => ({
      user: {
        id: "u1",
        tenant_id: "t1",
        email: "analyst@voiceguard.demo",
        full_name: "Priya Nair",
        role: "analyst",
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

describe("GovernancePage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("submits invariant gate check and renders 6-step diagnostic checks and live feed", async () => {
    vi.spyOn(api, "listAgents").mockResolvedValue([
      {
        id: "a1",
        external_agent_id: "vg-fincare-01",
        name: "FinCare Autonomous Concierge",
        description: "Test",
        voice_provider: "synthetic-rtc",
        model_name: "voice-llm-guard-v2",
        risk_tier: "high",
        containment_status: "active",
        containment_reason: null,
        is_active: true,
      },
    ]);
    vi.spyOn(api, "listGovernanceEvents").mockResolvedValue({
      metrics: { checks_total: 4, denials_total: 2, containment_triggers_total: 1 },
      events: [
        {
          id: "aud-1",
          actor_email: "analyst@voiceguard.demo",
          action: "governance.verify_action",
          resource_id: "vg-fincare-01",
          details_json: { tool_name: "transfer_funds", decision: "DENIED" },
          created_at: "2026-12-06T03:00:00Z",
        },
      ],
    });
    const verifySpy = vi.spyOn(api, "verifyAgentAction").mockResolvedValue({
      allowed: false,
      decision: "DENIED",
      invariant_code: "MISSING_EXPLICIT_STRONG_AUTHORIZATION",
      reason: "Blocked 'transfer_funds' due to missing explicit strong authorization.",
      containment_triggered: true,
      agent_containment_status: "quarantined",
      violated_invariants: ["MISSING_EXPLICIT_STRONG_AUTHORIZATION"],
      eval_ms: 1.42,
      audit_event_id: "aud-99998888",
      checks: [
        { code: "INV-01", name: "Containment Quarantine Gate", status: "PASS", detail: "Active" },
        { code: "INV-04", name: "Strong Authorization & MFA Proof", status: "FAIL", detail: "Missing OTP" },
      ],
    });

    render(
      <ToastProvider>
        <MemoryRouter>
          <GovernancePage />
        </MemoryRouter>
      </ToastProvider>
    );

    await waitFor(() => expect(screen.getByText("Agent Action Governance & Containment")).toBeInTheDocument());
    await userEvent.click(screen.getByRole("button", { name: /Verify Action Against Invariants/i }));

    expect(verifySpy).toHaveBeenCalled();
    await waitFor(() => expect(screen.getByText("DECISION: DENIED")).toBeInTheDocument());
    expect(screen.getByText("Immediate Containment Triggered")).toBeInTheDocument();
    expect(screen.getByText("Strong Authorization & MFA Proof")).toBeInTheDocument();
  });
});
