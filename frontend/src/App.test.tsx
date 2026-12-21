import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

const emptyConversations = { items: [], limit: 20, offset: 0, has_more: false };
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
      return Promise.resolve(jsonResponse({ configured: false, models: [], default_model_id: "" }));
    });
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<App />);

    fireEvent.click(screen.getByRole("button", { name: "Collapse sidebar" }));
    expect(container.querySelector(".app-frame")?.classList.contains("app-frame--collapsed")).toBe(true);
    expect(container.querySelector(".primary-navigation")?.querySelectorAll("button")).toHaveLength(3);
  });

  it("reports API errors without inventing service status", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL) => {
      if (String(input) === "/api/v1/health") return Promise.reject(new Error("offline"));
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
});
