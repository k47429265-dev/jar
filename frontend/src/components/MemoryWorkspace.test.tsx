import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MemoryWorkspace } from "./MemoryWorkspace";

function response(body: unknown): Response {
  return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
}

afterEach(() => vi.unstubAllGlobals());

describe("MemoryWorkspace", () => {
  it("loads and explicitly saves a categorized local memory", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url === "/api/v1/memory" && init?.method === "POST") {
        return response({ id: "memory-1", category: "preference", content: "I prefer short answers" });
      }
      if (url === "/api/v1/memory" || url === "/api/v1/knowledge/documents") {
        return response({ items: [] });
      }
      return response({ items: [] });
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<MemoryWorkspace />);

    const textarea = await screen.findByPlaceholderText("For example: I prefer concise answers.");
    fireEvent.change(textarea, { target: { value: "I prefer short answers" } });
    fireEvent.click(screen.getByRole("button", { name: "Save memory" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/memory",
      expect.objectContaining({ method: "POST" }),
    ));
  });
});
