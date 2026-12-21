import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TaskInspector } from "./TaskInspector";

function makeTask(status = "failed") {
  return {
    id: "task-1",
    conversation_id: "conversation-1",
    request: "Create and verify a note",
    model_id: "gpt-6-luna",
    status,
    current_operation: status === "failed" ? "Task stopped after a failed step" : "Writing the note",
    result_summary: null,
    pending_question: null,
    created_at: "2026-12-20T10:00:00Z",
    updated_at: "2026-12-20T10:00:01Z",
    completed_at: null,
    steps: [
      {
        id: "step-1",
        ordinal: 0,
        title: "Create note",
        description: "Create the approved text file.",
        tool_name: "workspace_create_file",
        status: status === "failed" ? "failed" : "running",
        attempts: 1,
        result_summary: null,
        error_code: status === "failed" ? "tool_execution_failed" : null,
        error_message: status === "failed" ? "The file operation failed safely." : null,
        verified: false,
        depends_on: [],
        approval: null,
      },
    ],
    events: [
      { id: 1, event_type: "step_failed", message: "The file operation failed safely.", step_id: "step-1", created_at: "2026-12-20T10:00:01Z" },
    ],
  };
}

function response(payload: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("TaskInspector", () => {
  it("starts a durable task and displays visible step failures and progress events", async () => {
    const task = makeTask();
    let created = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://local.test");
      const method = init?.method ?? "GET";
      if (url.pathname === "/api/v1/tasks" && method === "GET") {
        return response({ items: created ? [task] : [], limit: 30, offset: 0, has_more: false });
      }
      if (url.pathname === "/api/v1/tasks" && method === "POST") {
        created = true;
        return response(task, 202);
      }
      if (url.pathname === "/api/v1/tasks/task-1" && method === "GET") return response(task);
      return response({ message: "Not found" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<TaskInspector conversationId="conversation-1" configured modelId="gpt-6-luna" />);

    fireEvent.change(await screen.findByLabelText("New multi-step task"), {
      target: { value: "Create and verify a note" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Start task" }));

    expect(await screen.findByText("tool_execution_failed:")).toBeTruthy();
    expect(screen.getAllByText("The file operation failed safely.")).toHaveLength(2);
    expect(screen.getByRole("heading", { name: "Plan and progress" })).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/tasks", expect.objectContaining({
      method: "POST",
      body: JSON.stringify({
        request: "Create and verify a note",
        model_id: "gpt-6-luna",
        conversation_id: "conversation-1",
      }),
    }));
  });

  it("exposes pause, resume, and cancel controls for active tasks", async () => {
    let current = makeTask("running");
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://local.test");
      if (url.pathname === "/api/v1/tasks" && (init?.method ?? "GET") === "GET") {
        return response({ items: [current], limit: 30, offset: 0, has_more: false });
      }
      if (url.pathname === "/api/v1/tasks/task-1" && (init?.method ?? "GET") === "GET") return response(current);
      if (url.pathname.endsWith("/actions") && init?.method === "POST") {
        const body = JSON.parse(String(init.body)) as { action: string };
        current = { ...current, status: body.action === "pause" ? "paused" : "running" };
        return response({ status: "accepted" });
      }
      return response({ message: "Not found" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<TaskInspector conversationId="conversation-1" configured modelId="gpt-6-luna" />);

    await screen.findByText("Current operation:");
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Resume" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Cancel task" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([input, init]) =>
      String(input).endsWith("/actions") && String(init?.body).includes("cancel"),
    )).toBe(true));
  });
});
