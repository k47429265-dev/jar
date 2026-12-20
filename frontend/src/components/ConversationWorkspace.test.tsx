import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ConversationWorkspace } from "./ConversationWorkspace";

function response(payload: unknown, status = 200) {
  return { ok: status >= 200 && status < 300, status, json: async () => payload };
}

function createPersistenceMock() {
  const conversations = [
    {
      id: "conversation-1",
      title: "Saved conversation",
      created_at: "2026-12-20T00:00:00+00:00",
      updated_at: "2026-12-20T00:00:00+00:00",
    },
  ];
  const messages: Record<string, Array<Record<string, string>>> = {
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
  let sequence = 1;

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://local.test");
    const method = init?.method ?? "GET";
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : {};
    const conversationPath = url.pathname.match(/^\/api\/v1\/conversations\/([^/]+)(?:\/messages)?$/);

    if (url.pathname === "/api/v1/settings" && method === "GET") {
      return response({
        theme: "system",
        confirm_before_delete: confirmBeforeDelete,
        updated_at: "2026-12-20T00:00:00+00:00",
      });
    }
    if (url.pathname === "/api/v1/settings" && method === "PATCH") {
      confirmBeforeDelete = Boolean(body.confirm_before_delete);
      return response({
        theme: "system",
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
  it("opens saved messages, creates a conversation, saves a message, renames, and confirms deletion", async () => {
    const { fetchMock } = createPersistenceMock();
    vi.stubGlobal("fetch", fetchMock);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);

    render(<ConversationWorkspace />);

    const saved = await screen.findByRole("button", { name: "Saved conversation" });
    fireEvent.click(saved);
    expect(await screen.findByText("Persisted before reload")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Conversation title"), {
      target: { value: "Phase two notes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "New conversation" }));
    expect(await screen.findByRole("heading", { name: "Phase two notes" })).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Save a message"), {
      target: { value: "A saved local message" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save message" }));
    expect(await screen.findByText("A saved local message")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Rename Phase two notes" }));
    fireEvent.change(screen.getByLabelText("New conversation title"), {
      target: { value: "Renamed notes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("button", { name: "Renamed notes" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Delete Renamed notes" }));
    await waitFor(() => expect(confirm).toHaveBeenCalledWith("Delete “Renamed notes” and its messages?"));
    expect(await screen.findByRole("button", { name: "Saved conversation" })).toBeTruthy();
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
