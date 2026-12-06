import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { SettingsPage } from "../pages/SettingsPage";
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
      tenant: {
        id: "t1",
        name: "Acme Financial Voice",
        slug: "acme-fin",
        plan: "enterprise",
        is_active: true,
        created_at: "2026-12-05T00:00:00Z",
      },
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

describe("SettingsPage Credentials", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("issues scoped X-API-Key credential and displays one-time secret", async () => {
    vi.spyOn(api, "health").mockResolvedValue({
      status: "healthy",
      database: "connected",
      redis: "connected",
      queue_depth: 0,
      llm_mode: "demo",
      timestamp: "2026-12-05T00:00:00Z",
    });
    vi.spyOn(api, "listAgents").mockResolvedValue([]);
    vi.spyOn(api, "listUsers").mockResolvedValue([]);
    vi.spyOn(api, "listApiKeys").mockResolvedValue([]);
    vi.spyOn(api, "createApiKey").mockResolvedValue({
      id: "k1",
      tenant_id: "t1",
      name: "gateway-prod",
      key_prefix: "vg_key_abcdef",
      role: "analyst",
      is_active: true,
      last_used_at: null,
      expires_at: "2027-03-05T00:00:00Z",
      created_at: "2026-12-05T00:00:00Z",
      secret_key: "vg_key_abcdef_secret_token_value",
    });

    render(
      <ToastProvider>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </ToastProvider>
    );

    await waitFor(() => expect(screen.getByPlaceholderText("e.g. prod-voice-gateway")).toBeInTheDocument());
    await userEvent.type(screen.getByPlaceholderText("e.g. prod-voice-gateway"), "gateway-prod");
    await userEvent.click(screen.getByRole("button", { name: /Issue API Key/i }));

    await waitFor(() => expect(screen.getByText("vg_key_abcdef_secret_token_value")).toBeInTheDocument());
  });
});
