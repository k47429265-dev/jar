import { useEffect, useState } from "react";

import { ConversationWorkspace } from "./components/ConversationWorkspace";

type ApiState = "checking" | "online" | "offline";

function isHealthResponse(value: unknown): value is { status: "ok" } {
  return (
    typeof value === "object" &&
    value !== null &&
    "status" in value &&
    value.status === "ok"
  );
}

export function App() {
  const [apiState, setApiState] = useState<ApiState>("checking");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();

    async function checkApi(): Promise<void> {
      setApiState("checking");
      try {
        const response = await fetch("/api/v1/health", { signal: controller.signal });
        if (!response.ok) {
          throw new Error("Health endpoint returned an unsuccessful response");
        }
        const result: unknown = await response.json();
        if (!isHealthResponse(result)) {
          throw new Error("Health endpoint returned an unexpected response");
        }
        setApiState("online");
      } catch {
        if (!controller.signal.aborted) {
          setApiState("offline");
        }
      }
    }

    void checkApi();
    return () => controller.abort();
  }, [attempt]);

  return (
    <main className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="JARVIS home">
          <span className="brand-mark" aria-hidden="true">
            J
          </span>
          <span>JARVIS</span>
        </a>
        <span className="phase-label">CHAT ENGINE</span>
      </header>

      <section className="welcome" aria-labelledby="welcome-title">
        <p className="eyebrow">LOCAL ASSISTANT PLATFORM</p>
        <h1 id="welcome-title">A thoughtful assistant, kept in your control.</h1>
        <p className="welcome-copy">
          Stream conversation-aware responses through the server-configured AI provider. Your
          conversation history stays in the local JARVIS database.
        </p>
      </section>

      <section className="status-card" aria-labelledby="service-title">
        <div className="status-card-copy">
          <p className="eyebrow">SYSTEM CHECK</p>
          <h2 id="service-title">Local API</h2>
          <p className="service-detail">Connection to the versioned health endpoint</p>
        </div>
        <div className="status-action">
          <p className={`connection-state connection-state--${apiState}`} role="status">
            <span className="status-dot" aria-hidden="true" />
            {apiState === "checking" && "Checking service…"}
            {apiState === "online" && "Connected"}
            {apiState === "offline" && "Not connected"}
          </p>
          {apiState === "offline" && (
            <button className="retry-button" onClick={() => setAttempt((value) => value + 1)}>
              Retry connection
            </button>
          )}
        </div>
      </section>

      <ConversationWorkspace />

      <footer className="footer-note">
        <span className="footer-indicator" aria-hidden="true" />
        <span>Local development · Provider credentials remain on the backend</span>
      </footer>
    </main>
  );
}
