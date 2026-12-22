import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ResearchWorkspace } from "./ResearchWorkspace";

const report = {
  query: "Current research",
  retrieved_at: "2026-12-20T10:00:00Z",
  current_research: true,
  failure: null,
  report_markdown: "# Cited report\n\n[1](https://agency.gov/source)",
  sources: [{
    title: "Official source",
    url: "https://agency.gov/source",
    content: "A supported public evidence excerpt.",
    published_date: "2026-12-01",
    retrieved_at: "2026-12-20T10:00:00Z",
    is_stale: false,
    score: 0.9,
  }],
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("ResearchWorkspace", () => {
  it("searches public sources, displays citation metadata and downloads the report", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      if (String(input) === "/api/v1/research/status") {
        return { ok: true, status: 200, json: async () => ({ provider: "Tavily Search API", configured: true, provider_url: "https://api.tavily.com/search" }) };
      }
      if (String(input) === "/api/v1/research" && init?.method === "POST") {
        expect(JSON.parse(String(init.body))).toEqual({ query: "Current research" });
        return { ok: true, status: 200, json: async () => report };
      }
      return { ok: false, status: 404, json: async () => ({}) };
    });
    const createObjectURL = vi.fn(() => "blob:test-report");
    const revokeObjectURL = vi.fn();
    const downloadClick = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    vi.stubGlobal("fetch", fetchMock);
    vi.stubGlobal("URL", { ...URL, createObjectURL, revokeObjectURL });

    render(<ResearchWorkspace />);
    expect(await screen.findByText("Tavily Search API ready")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Research question"), { target: { value: "Current research" } });
    fireEvent.click(screen.getByRole("button", { name: "Research" }));
    expect(await screen.findByRole("link", { name: "Official source" })).toBeTruthy();
    expect(screen.getByText("A supported public evidence excerpt.")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Official source" }).getAttribute("href")).toBe("https://agency.gov/source");
    expect(screen.getByText(/Published 2026-12-01/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Download Markdown report" }));
    await waitFor(() => expect(createObjectURL).toHaveBeenCalledWith(expect.any(Blob)));
    expect(downloadClick).toHaveBeenCalledOnce();
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:test-report");
  });

  it("explains disabled configuration and makes retrieval failure visible", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      if (String(input) === "/api/v1/research/status") {
        return { ok: true, status: 200, json: async () => ({ provider: "Tavily Search API", configured: false, provider_url: "https://api.tavily.com/search" }) };
      }
      return { ok: false, status: 503, json: async () => ({ detail: { message: "External search is not configured." } }) };
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<ResearchWorkspace />);
    expect(await screen.findByText("Tavily Search API not configured")).toBeTruthy();
    expect(screen.getByText(/JARVIS_TAVILY_API_KEY/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Research", hidden: false }).hasAttribute("disabled")).toBe(true);
  });
});
