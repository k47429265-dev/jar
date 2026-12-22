import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

const emptyConversations = { items: [], limit: 20, offset: 0, has_more: false };
const emptyUsage = {
  configured: false, currency: "USD", limits: {
    daily_usd: "0", monthly_usd: "0", task_usd: "0", max_output_tokens: 2048,
    max_model_calls_per_task: 12, warning_thresholds: [50, 75, 90],
    fallback_enabled: false, role_models: {}, fallback_models: {}, complexity_threshold: 900,
  },
  today: { confirmed_usd: "0", estimated_usd: "0", pending_or_uncertain_usd: "0", used_usd: "0", remaining_usd: "0", limit_usd: "0" },
  month: { confirmed_usd: "0", estimated_usd: "0", pending_or_uncertain_usd: "0", used_usd: "0", remaining_usd: "0", limit_usd: "0" },
  warnings: [], by_provider: [], by_model: [], most_expensive_tasks: [], recent: [],
};
const defaultSettings = {
  theme: "system",
  confirm_before_delete: true,
  updated_at: "2026-12-20T00:00:00+00:00",
};

function jsonResponse(payload: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("shows the API health result and loads persisted data through same-origin endpoints", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/v1/health") return Promise.resolve(jsonResponse({ status: "ok" }));
      if (url.startsWith("/api/v1/conversations")) {
        return Promise.resolve(jsonResponse(emptyConversations));
      }
      if (url === "/api/v1/settings") return Promise.resolve(jsonResponse(defaultSettings));
      if (url === "/api/v1/usage/dashboard") return Promise.resolve(jsonResponse(emptyUsage));
      if (url === "/api/v1/usage/models") return Promise.resolve(jsonResponse({ items: [] }));
      if (url === "/api/v1/chat/configuration") return Promise.resolve(jsonResponse({ configured: false, provider: "multiple", models: [], default_model_id: "auto", budget_configured: false, fallback_enabled: false }));
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("Connected"));
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/health",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    await screen.findByRole("heading", { name: "Conversations" });
    expect(await screen.findByRole("heading", { name: "Usage & budgets" })).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/conversations?limit=20&offset=0",
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
  });

  it("provides keyboard navigation and a persistent low-resource toggle", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/v1/health") return Promise.resolve(jsonResponse({ status: "ok" }));
      if (url.startsWith("/api/v1/conversations")) return Promise.resolve(jsonResponse(emptyConversations));
      if (url === "/api/v1/settings") return Promise.resolve(jsonResponse(defaultSettings));
      if (url === "/api/v1/usage/dashboard") return Promise.resolve(jsonResponse(emptyUsage));
      if (url === "/api/v1/usage/models") return Promise.resolve(jsonResponse({ items: [] }));
      if (url === "/api/v1/chat/configuration") return Promise.resolve(jsonResponse({ configured: false, provider: "multiple", models: [], default_model_id: "auto", budget_configured: false, fallback_enabled: false }));
      return Promise.resolve(jsonResponse({ configured: false, models: [], default_model_id: "" }));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    const title = await screen.findByLabelText("Conversation title");
    window.dispatchEvent(new KeyboardEvent("keydown", { key: "N", ctrlKey: true, shiftKey: true, bubbles: true }));
    expect(document.activeElement).toBe(title);
    const lowResourceToggle = screen.getByRole("button", { name: /Low-resource mode/ });
    expect(lowResourceToggle.getAttribute("aria-pressed")).toBe("false");
    fireEvent.click(lowResourceToggle);
    await waitFor(() => expect(screen.getByRole("button", { name: /Low-resource mode/ }).getAttribute("aria-pressed")).toBe("true"));
    expect(document.documentElement.dataset.lowResource).toBe("true");
  });

  it("collapses the desktop sidebar without removing navigation controls", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/v1/health") return Promise.resolve(jsonResponse({ status: "ok" }));
      if (url.startsWith("/api/v1/conversations")) return Promise.resolve(jsonResponse(emptyConversations));
      if (url === "/api/v1/settings") return Promise.resolve(jsonResponse(defaultSettings));
      if (url === "/api/v1/usage/dashboard") return Promise.resolve(jsonResponse(emptyUsage));
      if (url === "/api/v1/usage/models") return Promise.resolve(jsonResponse({ items: [] }));
      if (url === "/api/v1/chat/configuration") return Promise.resolve(jsonResponse({ configured: false, provider: "multiple", models: [], default_model_id: "auto", budget_configured: false, fallback_enabled: false }));
      return Promise.resolve(jsonResponse({ configured: false, models: [], default_model_id: "" }));
    });
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(container.querySelector(".app-frame")?.classList.contains("app-frame--collapsed")).toBe(true);
    expect(container.querySelector(".primary-navigation")?.querySelectorAll("button")).toHaveLength(8);
  });

  it("loads the project workspace only after Projects navigation", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/v1/health") return Promise.resolve(jsonResponse({ status: "ok" }));
      if (url.startsWith("/api/v1/conversations")) return Promise.resolve(jsonResponse(emptyConversations));
      if (url === "/api/v1/settings") return Promise.resolve(jsonResponse(defaultSettings));
      if (url === "/api/v1/usage/dashboard") return Promise.resolve(jsonResponse(emptyUsage));
      if (url === "/api/v1/usage/models") return Promise.resolve(jsonResponse({ items: [] }));
      if (url === "/api/v1/chat/configuration") return Promise.resolve(jsonResponse({ configured: false, provider: "multiple", models: [], default_model_id: "auto", budget_configured: false, fallback_enabled: false }));
      if (url === "/api/v1/projects") return Promise.resolve(jsonResponse({ items: [] }));
      return Promise.resolve(jsonResponse({}, 404));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    await screen.findByRole("heading", { name: "Conversations" });
    expect(fetchMock).not.toHaveBeenCalledWith("/api/v1/projects");
    fireEvent.click(screen.getByRole("button", { name: "Projects" }));
    expect(await screen.findByRole("heading", { name: "Project workspaces" })).toBeTruthy();
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url === "/api/v1/projects")).toBe(true));
  });

  it("reports API errors without inventing service status", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input) === "/api/v1/health") return Promise.reject(new Error("offline"));
      if (String(input) === "/api/v1/usage/dashboard") return Promise.resolve(jsonResponse(emptyUsage));
      if (String(input) === "/api/v1/usage/models") return Promise.resolve(jsonResponse({ items: [] }));
      if (String(input) === "/api/v1/chat/configuration") return Promise.resolve(jsonResponse({ configured: false, provider: "multiple", models: [], default_model_id: "auto", budget_configured: false, fallback_enabled: false }));
      if (String(input).startsWith("/api/v1/conversations")) {
        return Promise.resolve(jsonResponse(emptyConversations));
      }
      return Promise.resolve(jsonResponse(defaultSettings));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<App />);

    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("Not connected"));
    expect(screen.getByRole("button", { name: "Retry connection" })).toBeTruthy();
  });

  it("loads the Creative Studio on demand and shows paid image generation disabled by default", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url === "/api/v1/health") return Promise.resolve(jsonResponse({ status: "ok" }));
      if (url.startsWith("/api/v1/conversations")) return Promise.resolve(jsonResponse(emptyConversations));
      if (url === "/api/v1/settings") return Promise.resolve(jsonResponse(defaultSettings));
      if (url === "/api/v1/usage/dashboard") return Promise.resolve(jsonResponse(emptyUsage));
      if (url === "/api/v1/usage/models") return Promise.resolve(jsonResponse({ items: [] }));
      if (url === "/api/v1/chat/configuration") return Promise.resolve(jsonResponse({ configured: false, provider: "multiple", models: [], default_model_id: "auto", budget_configured: false, fallback_enabled: false }));
      if (url === "/api/v1/creative/status") return Promise.resolve(jsonResponse({ image_generation_enabled: false, image_provider_configured: false, image_model: "gpt-image-2.6-flare", image_cost_disclosure: "Charges vary by token usage.", video_generation_enabled: false }));
      if (url === "/api/v1/creative/jobs?limit=50" || url === "/api/v1/artifacts?limit=100") return Promise.resolve(jsonResponse({ items: [] }));
      return Promise.resolve(jsonResponse({ items: [] }));
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);

    fireEvent.click(await screen.findByRole("button", { name: "Creative Studio" }));
    expect(await screen.findByRole("heading", { name: "Creative Studio" })).toBeTruthy();
    expect(await screen.findByText(/AI image generation is disabled or not configured/)).toBeTruthy();
    expect(screen.getByText(/Video generation is intentionally unavailable/)).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/creative/status", expect.any(Object));
  });

});
