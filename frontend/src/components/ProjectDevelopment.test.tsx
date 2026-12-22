import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProjectWorkspace } from "./ProjectWorkspace";

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), { status, headers: { "Content-Type": "application/json" } });
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("project development workflow", () => {
  it("reviews an AI proposal before applying generated files", async () => {
    const project = { id: "project-2", name: "Starter", description: "", instructions: "", updated_at: "2026-12-20T00:00:00Z" };
    const proposal = {
      plan: { project_name: "Greeting page", summary: "A simple welcome page.", template: "portfolio", architecture: "Static accessible HTML.", acceptance_checklist: ["Shows a greeting"], files: [{ path: "source/index.html", purpose: "Page markup", action: "create" }] },
      files: [{ path: "source/index.html", purpose: "Page markup", action: "create", content: "<!doctype html><h1>Hello</h1>", base_content: null, base_sha256: null }],
      execution_status: "not_executed",
      verification_status: "not_verified",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL): Promise<Response> => {
      const url = new URL(String(input), "http://local.test");
      if (url.pathname === "/api/v1/projects") return jsonResponse({ items: [project] });
      if (url.pathname.endsWith("/tree")) return jsonResponse({ project, entries: [] });
      if (url.pathname.endsWith("/snapshots")) return jsonResponse({ items: [] });
      if (url.pathname.endsWith("/development/propose")) return jsonResponse(proposal);
      if (url.pathname.endsWith("/development/apply")) return jsonResponse({ items: [{ path: "source/index.html" }], execution_status: "not_executed", verification_status: "not_verified" });
      return jsonResponse({ detail: { message: "unexpected request" } }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(window, "confirm").mockReturnValue(true);

    render(<ProjectWorkspace />);
    await screen.findByRole("option", { name: "Starter" });
    fireEvent.change(screen.getByLabelText("Open project"), { target: { value: project.id } });
    await screen.findByRole("heading", { name: "Build or modify this project" });
    fireEvent.change(screen.getByLabelText("What should the software do?"), { target: { value: "Create a welcoming page." } });
    fireEvent.click(screen.getByRole("button", { name: "Generate proposal" }));

    expect(await screen.findByText("Architecture")).toBeTruthy();
    expect(screen.getByText("Generated code status: not executed · verification status: not verified.")).toBeTruthy();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/development/apply"))).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Approve and apply these files" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/development/apply"))).toBe(true));
  });
});
