import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { LoginPage } from "../pages/LoginPage";
import { AuthProvider } from "../lib/auth";
import { ThemeProvider } from "../lib/theme";
import { ToastProvider } from "../lib/toast";
import { api } from "../lib/api";

describe("LoginPage", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders demo credential quick-fill buttons and submits login", async () => {
    const loginSpy = vi.spyOn(api, "login").mockResolvedValue({
      access_token: "fake-jwt",
      user: {
        id: "u1",
        tenant_id: "t1",
        email: "analyst@voiceguard.demo",
        full_name: "Priya Nair",
        role: "analyst",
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
    });

    render(
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <MemoryRouter>
              <LoginPage />
            </MemoryRouter>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    );

    const analystBtn = screen.getByRole("button", { name: "Security Analyst" });
    await userEvent.click(analystBtn);

    const emailInput = screen.getByLabelText("Work Email") as HTMLInputElement;
    expect(emailInput.value).toBe("analyst@voiceguard.demo");

    await userEvent.click(screen.getByRole("button", { name: "Sign In" }));
    expect(loginSpy).toHaveBeenCalledWith("analyst@voiceguard.demo", "AnalystPass123!");
  });
});
