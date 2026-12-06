import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { OverviewPage } from "../pages/OverviewPage";
import { CallsPage } from "../pages/CallsPage";
import { api } from "../lib/api";

describe("OverviewPage and CallsPage", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders KPI metrics fetched from backend overview API", async () => {
    vi.spyOn(api, "overview").mockResolvedValue({
      total_calls: 24,
      safe_calls: 15,
      unsafe_calls: 8,
      needs_review_calls: 1,
      queued_calls: 0,
      open_alerts: 6,
      critical_alerts: 3,
      total_findings: 12,
      severity_breakdown: [
        { severity: "critical", count: 4 },
        { severity: "high", count: 5 },
      ],
      category_breakdown: [{ category: "pii_disclosure", count: 4 }],
      daily_trends: [{ date: "2026-12-05", total_calls: 10, safe_calls: 6, unsafe_calls: 4, findings: 5 }],
      latency: { p50_ms: 2.1, p95_ms: 5.4, p99_ms: 7.2, avg_ms: 2.6 },
      llm_mode: "demo",
      simulated_calls_count: 24,
    });

    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("Security Overview")).toBeInTheDocument());
    expect(screen.getByText("24")).toBeInTheDocument();
    expect(screen.getByText("5.4 ms")).toBeInTheDocument();
    expect(screen.getByText(/Pii Disclosure/i)).toBeInTheDocument();
  });

  it("renders calls table from backend API", async () => {
    vi.spyOn(api, "listCalls").mockResolvedValue({
      items: [
        {
          id: "c1",
          tenant_id: "t1",
          external_call_id: "seed-call-002",
          agent_id: "a1",
          agent_name: "FinCare Concierge",
          status: "analyzed",
          safety_status: "unsafe",
          risk_score: 93.5,
          highest_severity: "critical",
          findings_count: 3,
          events_count: 3,
          is_simulated: true,
          started_at: "2026-12-05T10:00:00Z",
          analyzed_at: "2026-12-05T10:00:01Z",
          processing_latency_ms: 3.1,
          created_at: "2026-12-05T10:00:00Z",
        },
      ],
      total: 1,
      page: 1,
      page_size: 15,
      total_pages: 1,
    });

    render(
      <MemoryRouter>
        <CallsPage />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("seed-call-002")).toBeInTheDocument());
    expect(screen.getByText("93.5")).toBeInTheDocument();
  });
});
