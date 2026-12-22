import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProjectWorkspace } from "./ProjectWorkspace";

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), { status, headers: { "Content-Type": "application/json" } });
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("ProjectWorkspace", () => {
  it("loads a project on demand and tracks edits across editor tabs", async () => {
    const project = { id: "project-1", name: "Example", description: "", updated_at: "2026-12-20T00:00:00Z" };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      const url = new URL(String(input), "http://local.test");
      if (url.pathname === "/api/v1/projects") return jsonResponse({ items: [project] });
      if (url.pathname.endsWith("/tree")) return jsonResponse({ project, entries: [{ name: "source", path: "source", type: "directory", children: [{ name: "app.py", path: "source/app.py", type: "file", size_bytes: 8 }] }] });
      if (url.pathname.endsWith("/snapshots")) return jsonResponse({ items: [] });
      if (url.pathname.endsWith("/debug/history")) return jsonResponse({ items: [], max_attempts: 3 });
      if (url.pathname.endsWith("/files") && (init?.method ?? "GET") === "GET") return jsonResponse({ path: "source/app.py", content: "print(1)\n", size_bytes: 9 });
      if (url.pathname.endsWith("/files") && init?.method === "PUT") return jsonResponse({ path: "source/app.py", size_bytes: 9 });
      return jsonResponse({ detail: { message: "unexpected request" } }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ProjectWorkspace />);
    await screen.findByRole("option", { name: "Example" });
    fireEvent.change(screen.getByLabelText("Open project"), { target: { value: project.id } });
    fireEvent.click(await screen.findByRole("button", { name: /source\/app\.py/ }));
    const editor = await screen.findByRole("textbox", { name: "Edit source/app.py" });
    fireEvent.change(editor, { target: { value: "print(2)\n" } });
    expect(screen.getByText("Unsaved")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: /Save/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining("/files?path=source%2Fapp.py"), expect.objectContaining({ method: "PUT" })));
    await waitFor(() => expect(screen.queryByText("Unsaved")).toBeNull());
  });
});
