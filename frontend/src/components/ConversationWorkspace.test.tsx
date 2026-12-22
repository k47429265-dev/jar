import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ConversationWorkspace } from "./ConversationWorkspace";

function response(payload: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

function createPersistenceMock(configured = true, failChat = false, approvalEvents = false, budgetConfigured = true) {
  const conversations = [
    {
      id: "conversation-1",
      title: "Saved conversation",
      created_at: "2026-12-20T00:00:00+00:00",
      updated_at: "2026-12-20T00:00:00+00:00",
    },
  ];
  const messages: Record<string, Array<Record<string, string | number>>> = {
    "conversation-1": [
      {
        id: "message-1",
        conversation_id: "conversation-1",
        role: "user",
        content: "Persisted before reload",
        created_at: "2026-12-20T00:00:00+00:00",
      },
    ],
  };
  let confirmBeforeDelete = true;
  let theme = "system";
  let sequence = 1;

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://local.test");
    const method = init?.method ?? "GET";
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    const conversationPath = url.pathname.match(/^\/api\/v1\/conversations\/([^/]+)(?:\/messages)?$/);

    if (url.pathname === "/api/v1/tasks" && method === "GET") {
      return response({ items: [], limit: 30, offset: 0, has_more: false });
    }
    if (url.pathname === "/api/v1/chat/configuration" && method === "GET") {
      return response({
        configured,
        provider: "multiple",
        default_model_id: "auto",
        budget_configured: budgetConfigured,
        fallback_enabled: false,
        models: [
          { id: "openai:gpt-6-luna", provider: "openai", label: "gpt-6-luna", capabilities: ["text", "streaming", "tools", "structured_outputs"], configured, privacy_class: "api_no_training_default", privacy_notice: "OpenAI API use." },
          { id: "openai:gpt-6.1-terra", provider: "openai", label: "gpt-6.1-terra", capabilities: ["text", "streaming", "tools", "structured_outputs"], configured, privacy_class: "api_no_training_default", privacy_notice: "OpenAI API use." },
        ],
      });
    }
    if (url.pathname.endsWith("/chat") && method === "POST") {
      sequence += 1;
      const userMessage = {
        id: `message-${sequence}`,
        conversation_id: url.pathname.split("/")[4] ?? "conversation-1",
        role: "user",
        content: String(body.content),
        created_at: "2026-12-20T00:04:00+00:00",
      };
      if (failChat) {
        messages[userMessage.conversation_id] = [
          ...(messages[userMessage.conversation_id] ?? []),
          userMessage,
        ];
        return new Response(
          [
            `event: start\ndata: {"model_id":"${String(body.model_id)}"}\n\n`,
            `event: delta\ndata: ${JSON.stringify({ text: "partial answer" })}\n\n`,
            `event: error\ndata: ${JSON.stringify({
              code: "provider_unavailable",
              message: "The AI provider could not be reached.",
              incomplete: true,
            })}\n\n`,
          ].join(""),
          { status: 200, headers: { "Content-Type": "text/event-stream" } },
        );
      }
      const assistantMessage = {
        id: `message-${sequence + 1}`,
        conversation_id: userMessage.conversation_id,
        role: "assistant",
        content: "Hello from JARVIS.",
        created_at: "2026-12-20T00:04:01+00:00",
        model_id: String(body.model_id),
        input_tokens: 12,
        output_tokens: 4,
      };
      messages[userMessage.conversation_id] = [
        ...(messages[userMessage.conversation_id] ?? []),
        userMessage,
        assistantMessage,
      ];
      sequence += 1;
      const events = [
        `event: start\ndata: {"model_id":"${String(body.model_id)}"}\n\n`,
        ...(approvalEvents
          ? [
              `event: tool_activity\ndata: ${JSON.stringify({
                tool: "calculator",
                status: "completed",
                summary: "Calculate 2 + 2",
                message: "completed",
                result: { value: 4 },
              })}\n\n`,
              `event: tool_approval\ndata: ${JSON.stringify({
                approval_id: "approval-1",
                tool: "workspace_create_file",
                summary: "Create new file notes.txt in Notes",
                expires_at: "2026-12-20T00:05:00+00:00",
              })}\n\n`,
            ]
          : []),
        `event: delta\ndata: ${JSON.stringify({ text: "Hello " })}\n\n`,
        `event: delta\ndata: ${JSON.stringify({ text: "from JARVIS." })}\n\n`,
        `event: completed\ndata: ${JSON.stringify({ message: assistantMessage })}\n\n`,
      ].join("");
      return new Response(events, { status: 200, headers: { "Content-Type": "text/event-stream" } });
    }
    if (url.pathname === "/api/v1/tool-approvals/approval-1/decision" && method === "POST") {
      return response({ status: body.decision === "approve" ? "approved" : "rejected" });
    }
    if (url.pathname === "/api/v1/settings" && method === "GET") {
      return response({
        theme,
        confirm_before_delete: confirmBeforeDelete,
        updated_at: "2026-12-20T00:00:00+00:00",
      });
    }
    if (url.pathname === "/api/v1/settings" && method === "PATCH") {
      if (typeof body.confirm_before_delete === "boolean") confirmBeforeDelete = body.confirm_before_delete;
      if (typeof body.theme === "string") theme = body.theme;
      return response({
        theme,
        confirm_before_delete: confirmBeforeDelete,
        updated_at: "2026-12-20T00:01:00+00:00",
      });
    }
    if (url.pathname === "/api/v1/conversations" && method === "GET") {
      const offset = Number(url.searchParams.get("offset") ?? "0");
      const limit = Number(url.searchParams.get("limit") ?? "20");
      return response({
        items: conversations.slice(offset, offset + limit),
        limit,
        offset,
        has_more: offset + limit < conversations.length,
      });
    }
    if (url.pathname === "/api/v1/conversations" && method === "POST") {
      sequence += 1;
      const created = {
        id: `conversation-${sequence}`,
        title: String(body.title),
        created_at: "2026-12-20T00:02:00+00:00",
        updated_at: "2026-12-20T00:02:00+00:00",
      };
      conversations.unshift(created);
      messages[created.id] = [];
      return response(created, 201);
    }
    if (conversationPath) {
      const [, id] = conversationPath;
      const isMessageRoute = url.pathname.endsWith("/messages");
      const conversation = conversations.find((item) => item.id === id);
      if (isMessageRoute && method === "GET") {
        return response({ items: messages[id] ?? [], limit: 50, offset: 0, has_more: false });
      }
      if (isMessageRoute && method === "POST") {
        sequence += 1;
        const saved = {
          id: `message-${sequence}`,
          conversation_id: id,
          role: String(body.role),
          content: String(body.content),
          created_at: "2026-12-20T00:03:00+00:00",
        };
        messages[id] = [...(messages[id] ?? []), saved];
        return response(saved, 201);
      }
      if (conversation && method === "PATCH") {
        conversation.title = String(body.title);
        return response(conversation);
      }
      if (conversation && method === "DELETE") {
        conversations.splice(conversations.indexOf(conversation), 1);
        delete messages[id];
        return { ok: true, status: 204, json: async () => undefined };
      }
    }
    return response({ message: "not found" }, 404);
  });
  return { fetchMock, conversations };
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("ConversationWorkspace", () => {
  it("opens saved messages, streams chat, renames, and confirms deletion", async () => {
    const { fetchMock } = createPersistenceMock();
    vi.stubGlobal("fetch", fetchMock);
    render(<ConversationWorkspace />);

    const saved = await screen.findByRole("button", { name: "Saved conversation" });
    fireEvent.click(saved);
    expect(await screen.findByText("Persisted before reload")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Conversation title"), {
      target: { value: "Phase two notes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "New conversation" }));
    expect(await screen.findByRole("heading", { name: "Phase two notes" })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Message JARVIS"), {
      target: { value: "What is new?" },
    });
    await screen.findByRole("button", { name: "Send message" });
    const chatForm = screen.getByLabelText("Message JARVIS").closest("form");
    if (!chatForm) throw new Error("chat form was not rendered");
    fireEvent.submit(chatForm);
    fireEvent.submit(chatForm);
    expect(await screen.findByText("Hello from JARVIS.")).toBeTruthy();
    expect(fetchMock.mock.calls.filter(([input]) => String(input).endsWith("/chat"))).toHaveLength(1);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByRole("button", { name: "Copy" })).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/conversations/conversation-2/chat",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ content: "What is new?", model_id: "auto", private_mode: false }),
      }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Rename Phase two notes" }));
    fireEvent.change(screen.getByLabelText("New conversation title"), {
      target: { value: "Renamed notes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("button", { name: "Renamed notes" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Delete Renamed notes" }));
    expect(await screen.findByRole("alertdialog", { name: "Delete this conversation?" })).toBeTruthy();
    expect(screen.getByText(/permanently removed from this device/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Delete conversation" }));
    expect(await screen.findByRole("button", { name: "Saved conversation" })).toBeTruthy();
  });

  it("shows partial output as unsaved when the provider stream fails", async () => {
    const { fetchMock } = createPersistenceMock(true, true);
    vi.stubGlobal("fetch", fetchMock);
    render(<ConversationWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "Saved conversation" }));
    fireEvent.change(await screen.findByLabelText("Message JARVIS"), {
      target: { value: "Try this request" },
    });
    const form = screen.getByLabelText("Message JARVIS").closest("form");
    if (!form) throw new Error("chat form was not rendered");
    fireEvent.submit(form);

    expect((await screen.findByRole("alert")).textContent).toContain("The AI provider could not be reached.");
    expect(await screen.findByText("partial answer")).toBeTruthy();
    expect(screen.getByText(/incomplete draft, not saved/)).toBeTruthy();
  });

  it("blocks chat when the provider is configured but spend limits remain zero", async () => {
    const { fetchMock } = createPersistenceMock(true, false, false, false);
    vi.stubGlobal("fetch", fetchMock);
    render(<ConversationWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "Saved conversation" }));
    expect(await screen.findByText(/Set positive daily, monthly, and per-task budgets/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Send message" })).toHaveProperty("disabled", true);
    expect(fetchMock.mock.calls.filter(([input]) => String(input).endsWith("/chat"))).toHaveLength(0);
  });

  it("clearly disables chat when the backend has no provider key", async () => {
    const { fetchMock } = createPersistenceMock(false);
    vi.stubGlobal("fetch", fetchMock);
    render(<ConversationWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "Saved conversation" }));
    expect(await screen.findByText(/Configure an allowlisted backend provider/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Send message" })).toHaveProperty("disabled", true);
    expect(screen.getByText(/Keys remain on the backend/)).toBeTruthy();
  });

  it("can collapse history while keeping the settings controls available", async () => {
    const { fetchMock } = createPersistenceMock();
    vi.stubGlobal("fetch", fetchMock);
    render(<ConversationWorkspace />);

    await screen.findByRole("button", { name: "Saved conversation" });
    fireEvent.click(screen.getByRole("button", { name: "Hide history" }));
    expect(screen.queryByRole("button", { name: "Saved conversation" })).toBeNull();
    expect(screen.getByLabelText("Appearance")).toBeTruthy();
    expect(screen.getByRole("checkbox", { name: "Ask before deleting" })).toBeTruthy();
  });

  it("persists the selected theme through the safe settings endpoint", async () => {
    const { fetchMock } = createPersistenceMock();
    vi.stubGlobal("fetch", fetchMock);
    const onThemeChange = vi.fn();
    render(<ConversationWorkspace onThemeChange={onThemeChange} />);

    fireEvent.change(await screen.findByLabelText("Appearance"), { target: { value: "dark" } });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/settings",
      expect.objectContaining({ method: "PATCH", body: JSON.stringify({ theme: "dark" }) }),
    ));
    expect(onThemeChange).toHaveBeenCalledWith("dark");
  });

  it("renders tool results and exposes an explicit approval decision", async () => {
    const { fetchMock } = createPersistenceMock(true, false, true);
    vi.stubGlobal("fetch", fetchMock);
    render(<ConversationWorkspace />);

    fireEvent.click(await screen.findByRole("button", { name: "Saved conversation" }));
    fireEvent.change(await screen.findByLabelText("Message JARVIS"), {
      target: { value: "Create a note" },
    });
    const form = screen.getByLabelText("Message JARVIS").closest("form");
    if (!form) throw new Error("chat form was not rendered");
    fireEvent.submit(form);

    expect(await screen.findByText("Tool activity")).toBeTruthy();
    expect(await screen.findByText(/value/)).toBeTruthy();
    expect(await screen.findByRole("button", { name: "Approve this action" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Approve this action" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/tool-approvals/approval-1/decision",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ decision: "approve" }),
      }),
    ));
  });

  it("persists the delete-confirmation preference", async () => {
    const { fetchMock } = createPersistenceMock();
    vi.stubGlobal("fetch", fetchMock);
    render(<ConversationWorkspace />);

    const confirmationToggle = await screen.findByRole("checkbox", { name: "Ask before deleting" });
    fireEvent.click(confirmationToggle);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        "/api/v1/settings",
        expect.objectContaining({
          method: "PATCH",
          body: JSON.stringify({ confirm_before_delete: false }),
        }),
      );
    });
  });
});
