import { lazy, Suspense, useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import "../chat.css";
import {
  apiRequest,
  streamChat,
  type AppSettings,
  type ChatConfiguration,
  type Conversation,
  type Message,
  type Page,
} from "../api";

const MarkdownContent = lazy(() => import("./MarkdownContent"));
const CONVERSATION_PAGE_SIZE = 20;
const MESSAGE_PAGE_SIZE = 50;

export function ConversationWorkspace() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [hasMoreConversations, setHasMoreConversations] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [messageOffset, setMessageOffset] = useState(0);
  const [hasMoreMessages, setHasMoreMessages] = useState(false);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [chatConfiguration, setChatConfiguration] = useState<ChatConfiguration | null>(null);
  const [selectedModel, setSelectedModel] = useState("");
  const [chatLoading, setChatLoading] = useState(true);
  const [chatBusy, setChatBusy] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const [partialDraft, setPartialDraft] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const streamController = useRef<AbortController | null>(null);
  const chatBusyRef = useRef(false);
  const [newTitle, setNewTitle] = useState("");
  const [draftMessage, setDraftMessage] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadConversations = useCallback(async (offset = 0, append = false) => {
    const page = await apiRequest<Page<Conversation>>(
      `/api/v1/conversations?limit=${CONVERSATION_PAGE_SIZE}&offset=${offset}`,
    );
    setConversations((current) => (append ? [...current, ...page.items] : page.items));
    setHasMoreConversations(page.has_more);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    apiRequest<ChatConfiguration>("/api/v1/chat/configuration", { signal: controller.signal })
      .then((configuration) => {
        setChatConfiguration(configuration);
        setSelectedModel(configuration.default_model_id);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setChatError(reason instanceof Error ? reason.message : "Could not check AI configuration.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setChatLoading(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    Promise.all([
      apiRequest<Page<Conversation>>(
        `/api/v1/conversations?limit=${CONVERSATION_PAGE_SIZE}&offset=0`,
        { signal: controller.signal },
      ),
      apiRequest<AppSettings>("/api/v1/settings", { signal: controller.signal }),
    ])
      .then(([page, appSettings]) => {
        setConversations(page.items);
        setHasMoreConversations(page.has_more);
        setSettings(appSettings);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Could not load saved conversations.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setMessages([]);
      setMessageOffset(0);
      setHasMoreMessages(false);
      return;
    }
    const controller = new AbortController();
    setMessages([]);
    setError(null);
    apiRequest<Page<Message>>(
      `/api/v1/conversations/${selectedId}/messages?limit=${MESSAGE_PAGE_SIZE}&offset=0`,
      { signal: controller.signal },
    )
      .then((page) => {
        setMessages(page.items);
        setMessageOffset(page.items.length);
        setHasMoreMessages(page.has_more);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Could not load messages.");
        }
      });
    return () => {
      controller.abort();
      streamController.current?.abort();
    };
  }, [selectedId]);

  async function createConversation(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setWorking(true);
    setError(null);
    try {
      const conversation = await apiRequest<Conversation>("/api/v1/conversations", {
        method: "POST",
        body: JSON.stringify({ title: newTitle.trim() || "New conversation" }),
      });
      setConversations((current) => [conversation, ...current]);
      setSelectedId(conversation.id);
      setNewTitle("");
      await loadConversations(0, false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create the conversation.");
    } finally {
      setWorking(false);
    }
  }

  async function renameConversation(event: FormEvent<HTMLFormElement>, id: string): Promise<void> {
    event.preventDefault();
    setWorking(true);
    setError(null);
    try {
      const updated = await apiRequest<Conversation>(`/api/v1/conversations/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ title: editingTitle.trim() }),
      });
      setConversations((current) => current.map((item) => (item.id === id ? updated : item)));
      setEditingId(null);
      setEditingTitle("");
      await loadConversations(0, false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not rename the conversation.");
    } finally {
      setWorking(false);
    }
  }

  async function deleteConversation(conversation: Conversation): Promise<void> {
    if (settings?.confirm_before_delete && !window.confirm(`Delete “${conversation.title}” and its messages?`)) {
      return;
    }
    setWorking(true);
    setError(null);
    try {
      await apiRequest<void>(`/api/v1/conversations/${conversation.id}`, { method: "DELETE" });
      const remaining = conversations.filter((item) => item.id !== conversation.id);
      setConversations(remaining);
      if (selectedId === conversation.id) setSelectedId(remaining[0]?.id ?? null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete the conversation.");
    } finally {
      setWorking(false);
    }
  }

  async function sendChatMessage(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const content = draftMessage.trim();
    if (!selectedId || !content || chatBusyRef.current || !chatConfiguration?.configured) return;
    chatBusyRef.current = true;
    setChatBusy(true);
    setChatError(null);
    setPartialDraft(false);
    setStreamingText("");
    const controller = new AbortController();
    streamController.current = controller;
    let userTurnAdded = false;
    try {
      await streamChat(
        selectedId,
        { content, model_id: selectedModel },
        controller.signal,
        {
          onStart: () => {
            userTurnAdded = true;
            setMessages((current) => [
              ...current,
              {
                id: `local-${Date.now()}`,
                conversation_id: selectedId,
                role: "user",
                content,
                created_at: new Date().toISOString(),
              },
            ]);
            setDraftMessage("");
          },
          onDelta: (text) => setStreamingText((current) => current + text),
          onComplete: (message) => {
            setMessages((current) => [...current, message]);
            setStreamingText("");
            setPartialDraft(false);
            void loadConversations(0, false);
          },
          onError: (streamError) => {
            setChatError(streamError.message);
            setPartialDraft(Boolean(streamError.incomplete));
          },
        },
      );
    } catch (reason) {
      if (!(reason instanceof DOMException && reason.name === "AbortError")) {
        setChatError(reason instanceof Error ? reason.message : "The chat request failed.");
        setPartialDraft(userTurnAdded && Boolean(streamingText));
      }
    } finally {
      chatBusyRef.current = false;
      setChatBusy(false);
      streamController.current = null;
    }
  }

  function stopGeneration(): void {
    setChatError("Generation stopped. The partial assistant draft was not saved.");
    setPartialDraft(Boolean(streamingText));
    streamController.current?.abort();
  }

  async function loadOlderMessages(): Promise<void> {
    if (!selectedId) return;
    setWorking(true);
    try {
      const page = await apiRequest<Page<Message>>(
        `/api/v1/conversations/${selectedId}/messages?limit=${MESSAGE_PAGE_SIZE}&offset=${messageOffset}`,
      );
      setMessages((current) => {
        const knownIds = new Set(current.map((message) => message.id));
        return [...current, ...page.items.filter((message) => !knownIds.has(message.id))];
      });
      setMessageOffset((current) => current + page.items.length);
      setHasMoreMessages(page.has_more);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load older messages.");
    } finally {
      setWorking(false);
    }
  }

  async function loadMoreConversations(): Promise<void> {
    setWorking(true);
    try {
      await loadConversations(conversations.length, true);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load more conversations.");
    } finally {
      setWorking(false);
    }
  }

  async function updateConfirmBeforeDelete(checked: boolean): Promise<void> {
    setError(null);
    try {
      const updated = await apiRequest<AppSettings>("/api/v1/settings", {
        method: "PATCH",
        body: JSON.stringify({ confirm_before_delete: checked }),
      });
      setSettings(updated);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save the preference.");
    }
  }

  const selectedConversation = conversations.find((item) => item.id === selectedId) ?? null;

  return (
    <section className="workspace-card" aria-labelledby="conversations-title">
      <div className="workspace-heading">
        <div>
          <p className="eyebrow">LOCAL PERSISTENCE</p>
          <h2 id="conversations-title">Conversations</h2>
        </div>
        <span className="storage-label">Saved on this device</span>
      </div>

      <form className="create-conversation-form" onSubmit={(event) => void createConversation(event)}>
        <label className="sr-only" htmlFor="new-conversation-title">Conversation title</label>
        <input
          id="new-conversation-title"
          maxLength={120}
          onChange={(event) => setNewTitle(event.target.value)}
          placeholder="Name this conversation (optional)"
          value={newTitle}
        />
        <button className="primary-button" disabled={working} type="submit">
          New conversation
        </button>
      </form>

      {error && <p className="workspace-error" role="alert">{error}</p>}

      <div className="conversation-layout">
        <aside className="conversation-list" aria-label="Saved conversations">
          {loading && <p className="empty-state">Loading saved conversations…</p>}
          {!loading && conversations.length === 0 && (
            <p className="empty-state">No conversations yet. Create one to get started.</p>
          )}
          {conversations.map((conversation) => (
            <div
              className={`conversation-row${selectedId === conversation.id ? " is-selected" : ""}`}
              key={conversation.id}
            >
              {editingId === conversation.id ? (
                <form onSubmit={(event) => void renameConversation(event, conversation.id)}>
                  <label className="sr-only" htmlFor={`rename-${conversation.id}`}>New conversation title</label>
                  <input
                    autoFocus
                    id={`rename-${conversation.id}`}
                    maxLength={120}
                    onChange={(event) => setEditingTitle(event.target.value)}
                    value={editingTitle}
                  />
                  <div className="row-actions">
                    <button className="text-button" disabled={working} type="submit">Save</button>
                    <button className="text-button" onClick={() => setEditingId(null)} type="button">Cancel</button>
                  </div>
                </form>
              ) : (
                <>
                  <button
                    aria-current={selectedId === conversation.id ? "page" : undefined}
                    className="conversation-select"
                    onClick={() => setSelectedId(conversation.id)}
                    type="button"
                  >
                    {conversation.title}
                  </button>
                  <div className="row-actions">
                    <button
                      aria-label={`Rename ${conversation.title}`}
                      className="text-button"
                      onClick={() => {
                        setEditingId(conversation.id);
                        setEditingTitle(conversation.title);
                      }}
                      type="button"
                    >
                      Rename
                    </button>
                    <button
                      aria-label={`Delete ${conversation.title}`}
                      className="text-button danger-button"
                      disabled={working}
                      onClick={() => void deleteConversation(conversation)}
                      type="button"
                    >
                      Delete
                    </button>
                  </div>
                </>
              )}
            </div>
          ))}
          {hasMoreConversations && (
            <button className="text-button load-more" disabled={working} onClick={() => void loadMoreConversations()} type="button">
              Load more conversations
            </button>
          )}
          {settings && (
            <label className="delete-preference">
              <input
                checked={settings.confirm_before_delete}
                onChange={(event) => void updateConfirmBeforeDelete(event.target.checked)}
                type="checkbox"
              />
              Ask before deleting
            </label>
          )}
        </aside>

        <div className="message-panel" aria-label="Conversation messages">
          {selectedConversation ? (
            <>
              <div className="message-heading">
                <div>
                  <p className="eyebrow">SAVED TRANSCRIPT</p>
                  <h3>{selectedConversation.title}</h3>
                </div>
                <div className="chat-model-control">
                  {chatLoading ? (
                    <span className="storage-label" role="status">Loading chat configuration…</span>
                  ) : chatConfiguration?.configured ? (
                    <>
                      <span className="chat-connection-state" role="status">
                        Key configured · checked on send
                      </span>
                      <label className="model-select-label">
                        <span>Model</span>
                        <select
                          aria-label="AI model"
                          disabled={chatBusy || chatConfiguration.models.length < 2}
                          onChange={(event) => setSelectedModel(event.target.value)}
                          value={selectedModel}
                        >
                          {chatConfiguration.models.map((model) => (
                            <option key={model.id} value={model.id}>
                              {model.label}
                            </option>
                          ))}
                        </select>
                      </label>
                    </>
                  ) : (
                    <span className="configuration-state" role="status">
                      Provider key not configured
                    </span>
                  )}
                </div>
              </div>
              {chatError && <p className="chat-error" role="alert">{chatError}</p>}
              {chatLoading && <p className="chat-state" role="status">Loading chat configuration…</p>}
              {!chatLoading && !chatConfiguration && (
                <p className="chat-state">Could not load provider settings. Retry the page after checking the local API.</p>
              )}
              {!chatLoading && chatConfiguration && !chatConfiguration.configured && (
                <p className="chat-state">
                  Add <code>OPENAI_API_KEY</code> to the backend environment to enable streaming chat. The key is never sent to the browser.
                </p>
              )}
              <div className="message-list" aria-live="polite">
                {hasMoreMessages && (
                  <button className="text-button load-more" disabled={working} onClick={() => void loadOlderMessages()} type="button">
                    Load more messages
                  </button>
                )}
                {messages.length === 0 && (
                  <p className="empty-state">No messages saved in this conversation.</p>
                )}
                {messages.map((message) => (
                  <article className="message-item" key={message.id}>
                    <div className="message-item-heading">
                      <p className="message-role">{message.role === "user" ? "You" : "JARVIS"}</p>
                      {message.role === "assistant" && (
                        <button
                          className="text-button"
                          onClick={() => void navigator.clipboard.writeText(message.content)}
                          type="button"
                        >
                          Copy
                        </button>
                      )}
                    </div>
                    {message.role === "assistant" ? (
                      <div className="message-content markdown-content">
                        <Suspense fallback={<span>Rendering formatted response…</span>}>
                          <MarkdownContent content={message.content} />
                        </Suspense>
                      </div>
                    ) : (
                      <p className="message-content">{message.content}</p>
                    )}
                    {message.model_id && (
                      <p className="message-metadata">
                        {message.model_id}
                        {message.input_tokens != null && message.output_tokens != null &&
                          ` · ${message.input_tokens} input / ${message.output_tokens} output tokens`}
                      </p>
                    )}
                    <time dateTime={message.created_at}>{new Date(message.created_at).toLocaleString()}</time>
                  </article>
                ))}
                {streamingText && (
                  <article className="message-item message-item--streaming" aria-label="Assistant response in progress">
                    <p className="message-role">JARVIS · {partialDraft ? "incomplete draft, not saved" : "generating"}</p>
                    <div className="message-content markdown-content">
                      <Suspense fallback={<span>Rendering formatted response…</span>}>
                        <MarkdownContent content={streamingText} />
                      </Suspense>
                    </div>
                  </article>
                )}
              </div>
              <form className="message-form" onSubmit={(event) => void sendChatMessage(event)}>
                <label className="sr-only" htmlFor="message-content">Message JARVIS</label>
                <textarea
                  id="message-content"
                  disabled={chatBusy}
                  maxLength={20_000}
                  onChange={(event) => setDraftMessage(event.target.value)}
                  placeholder={chatConfiguration?.configured ? "Ask JARVIS anything…" : "Configure a provider to start a chat…"}
                  rows={3}
                  value={draftMessage}
                />
                <div className="message-form-footer">
                  <span>{chatBusy ? "Generating a response…" : "Chat history is stored locally on this device."}</span>
                  {chatBusy ? (
                    <button className="stop-button" onClick={stopGeneration} type="button">Stop generating</button>
                  ) : (
                    <button
                      className="primary-button"
                      disabled={working || chatLoading || !chatConfiguration?.configured || !draftMessage.trim()}
                      type="submit"
                    >
                      Send message
                    </button>
                  )}
                </div>
              </form>
            </>
          ) : (
            <div className="empty-workspace">
              <p className="eyebrow">YOUR LOCAL HISTORY</p>
              <h3>Select a conversation</h3>
              <p>Saved conversations and messages remain on this device across restarts.</p>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
