import { cleanup, render, screen, waitFor } from "@testing-library/react";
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
