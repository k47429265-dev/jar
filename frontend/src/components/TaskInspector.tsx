import { useCallback, useEffect, useState, type FormEvent } from "react";
import { apiRequest, type AgentTaskDetail, type AgentTaskSummary, type Page } from "../api";
import "../task-inspector.css";

type TaskInspectorProps = {
  conversationId: string;
  configured: boolean;
  modelId: string;
};

const ACTIVE_STATES = new Set([
  "queued",
  "planning",
  "running",
  "paused",
  "waiting_for_approval",
  "waiting_for_input",
  "verifying",
  "cancel_requested",
]);

export function TaskInspector({ conversationId, configured, modelId }: TaskInspectorProps) {
  const [tasks, setTasks] = useState<AgentTaskSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<AgentTaskDetail | null>(null);
  const [request, setRequest] = useState("");
  const [evidence, setEvidence] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refreshList = useCallback(async () => {
    const page = await apiRequest<Page<AgentTaskSummary>>(
      `/api/v1/tasks?conversation_id=${encodeURIComponent(conversationId)}&limit=30&offset=0`,
    );
    setTasks(page.items);
    setSelectedId((current) => current && page.items.some((task) => task.id === current) ? current : page.items[0]?.id ?? null);
  }, [conversationId]);

  const refreshDetail = useCallback(async (taskId: string) => {
    const current = await apiRequest<AgentTaskDetail>(`/api/v1/tasks/${taskId}`);
    setDetail(current);
  }, []);

  useEffect(() => {
    let active = true;
    setTasks([]);
    setSelectedId(null);
    setDetail(null);
    setError(null);
    void apiRequest<Page<AgentTaskSummary>>(
      `/api/v1/tasks?conversation_id=${encodeURIComponent(conversationId)}&limit=30&offset=0`,
    ).then((page) => {
      if (!active) return;
      setTasks(page.items);
      setSelectedId(page.items[0]?.id ?? null);
    }).catch((reason: unknown) => {
      if (active) setError(reason instanceof Error ? reason.message : "Could not load saved tasks.");
    });
    return () => { active = false; };
  }, [conversationId]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let active = true;
    const load = () => {
      void apiRequest<AgentTaskDetail>(`/api/v1/tasks/${selectedId}`)
        .then((value) => { if (active) setDetail(value); })
        .catch((reason: unknown) => {
          if (active) setError(reason instanceof Error ? reason.message : "Could not load task details.");
        });
    };
    load();
    const timer = window.setInterval(load, 1200);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [selectedId]);

  async function createTask(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const text = request.trim();
    if (!text || !configured || busy) return;
    setBusy(true);
    setError(null);
    try {
      const created = await apiRequest<AgentTaskDetail>("/api/v1/tasks", {
        method: "POST",
        body: JSON.stringify({ request: text, model_id: modelId, conversation_id: conversationId }),
      });
      setRequest("");
      setDetail(created);
      setSelectedId(created.id);
      await refreshList();
      setSelectedId(created.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not start the task.");
    } finally {
      setBusy(false);
    }
  }

  async function sendAction(action: "pause" | "resume" | "cancel"): Promise<void> {
    if (!detail) return;
    setError(null);
    try {
      await apiRequest(`/api/v1/tasks/${detail.id}/actions`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
      await refreshDetail(detail.id);
      await refreshList();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update the task.");
    }
  }

  async function provideInput(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (!detail || !request.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await apiRequest(`/api/v1/tasks/${detail.id}/input`, {
        method: "POST",
        body: JSON.stringify({ response: request.trim() }),
      });
      setRequest("");
      await refreshDetail(detail.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not send your response.");
    } finally {
      setBusy(false);
    }
  }

  async function decideApproval(approvalId: string, decision: "approve" | "reject"): Promise<void> {
    setError(null);
    try {
      await apiRequest(`/api/v1/tool-approvals/${approvalId}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      if (detail) await refreshDetail(detail.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not record the approval.");
    }
  }

  async function reconcile(resolution: "confirmed_completed" | "confirmed_not_completed"): Promise<void> {
    if (!detail || evidence.trim().length < 10) return;
    setBusy(true);
    setError(null);
    try {
      await apiRequest(`/api/v1/tasks/${detail.id}/reconcile`, {
        method: "POST",
        body: JSON.stringify({ resolution, evidence: evidence.trim() }),
      });
      setEvidence("");
      await refreshDetail(detail.id);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not record the reconciliation.");
    } finally {
      setBusy(false);
    }
  }

  const active = detail ? ACTIVE_STATES.has(detail.status) : false;
  const waitingApproval = detail?.status === "waiting_for_approval";

  return (
    <section className="task-inspector" aria-labelledby="task-inspector-title">
      <div className="task-inspector-heading">
        <div>
          <p className="eyebrow">DURABLE EXECUTION</p>
          <h3 id="task-inspector-title">Task inspector</h3>
        </div>
        {detail && active && (
          <div className="task-controls">
            {detail.status === "paused" ? (
              <button type="button" onClick={() => void sendAction("resume")}>Resume</button>
            ) : (
              <button type="button" disabled={!(["running", "planning", "waiting_for_approval"].includes(detail.status))} onClick={() => void sendAction("pause")}>Pause</button>
            )}
            <button type="button" onClick={() => void sendAction("cancel")}>Cancel task</button>
          </div>
        )}
      </div>

      <form className="task-create-form" onSubmit={(event) => void createTask(event)}>
        <label htmlFor="task-request">New multi-step task</label>
        <textarea
          id="task-request"
          maxLength={20_000}
          onChange={(event) => setRequest(event.target.value)}
          placeholder={configured ? "Describe the task JARVIS should plan…" : "Configure the backend provider to start tasks…"}
          rows={2}
          value={request}
          disabled={busy || !configured}
        />
        <button type="submit" disabled={busy || !configured || !request.trim()}>
          {busy ? "Working…" : "Start task"}
        </button>
      </form>

      {error && <p className="task-error" role="alert">{error}</p>}
      <div className="task-inspector-layout">
        <nav className="task-history" aria-label="Saved tasks">
          {tasks.length === 0 ? <p className="empty-state">No tasks in this conversation yet.</p> : tasks.map((task) => (
            <button
              aria-current={selectedId === task.id ? "true" : undefined}
              className={selectedId === task.id ? "task-history-item is-selected" : "task-history-item"}
              key={task.id}
              onClick={() => setSelectedId(task.id)}
              type="button"
            >
              <strong>{task.request}</strong>
              <span>{task.status.replaceAll("_", " ")}</span>
            </button>
          ))}
        </nav>

        {detail ? (
          <div className="task-detail" aria-live="polite">
            <p><strong>Status:</strong> {detail.status.replaceAll("_", " ")}</p>
            <p><strong>Current operation:</strong> {detail.current_operation ?? "None"}</p>
            {detail.result_summary && <p className="task-result"><strong>Verified result:</strong> {detail.result_summary}</p>}
            {detail.pending_question && (
              <form className="task-input-form" onSubmit={(event) => void provideInput(event)}>
                <p><strong>JARVIS needs clarification:</strong> {detail.pending_question}</p>
                <label htmlFor="task-clarification">Your response</label>
                <textarea id="task-clarification" value={request} onChange={(event) => setRequest(event.target.value)} rows={2} />
                <button type="submit" disabled={busy || !request.trim()}>Send response</button>
              </form>
            )}
            {waitingApproval && detail.steps.filter((step) => step.status === "waiting_for_approval" && step.approval?.status === "pending").map((step) => (
              <div className="task-approval" key={step.id}>
                <p><strong>Approval required:</strong> {step.approval?.summary}</p>
                <button type="button" onClick={() => step.approval && void decideApproval(step.approval.id, "approve")}>Approve exact action</button>
                <button type="button" onClick={() => step.approval && void decideApproval(step.approval.id, "reject")}>Reject</button>
              </div>
            ))}
            {detail.steps.some((step) => step.status === "reconciliation_required") && (
              <div className="task-reconciliation">
                <p><strong>Operation outcome is uncertain.</strong> Inspect the approved scope before choosing. JARVIS will not retry this action automatically.</p>
                <label htmlFor="reconciliation-evidence">What did you verify?</label>
                <textarea id="reconciliation-evidence" value={evidence} onChange={(event) => setEvidence(event.target.value)} rows={2} />
                <button type="button" disabled={busy || evidence.trim().length < 10} onClick={() => void reconcile("confirmed_completed")}>I verified it completed</button>
                <button type="button" disabled={busy || evidence.trim().length < 10} onClick={() => void reconcile("confirmed_not_completed")}>I verified it did not complete</button>
              </div>
            )}
            <h4>Plan and progress</h4>
            {detail.steps.length === 0 ? <p>Planning is in progress; no executable steps are saved yet.</p> : (
              <ol className="task-step-list">
                {detail.steps.map((step) => (
                  <li className={`task-step task-step--${step.status}`} key={step.id}>
                    <strong>{step.title}</strong>
                    <span className="task-step-status">{step.status.replaceAll("_", " ")}{step.verified ? " · verified" : ""}</span>
                    <p>{step.description}</p>
                    {step.depends_on.length > 0 && <small>Depends on {step.depends_on.length} prior step(s)</small>}
                    {step.error_message && <p className="task-step-error"><strong>{step.error_code ?? "Tool error"}:</strong> {step.error_message}</p>}
                  </li>
                ))}
              </ol>
            )}
            <h4>Progress events</h4>
            <ol className="task-event-list" aria-label="Task progress events">
              {detail.events.map((event) => <li key={event.id}><time dateTime={event.created_at}>{new Date(event.created_at).toLocaleTimeString()}</time> {event.message}</li>)}
            </ol>
          </div>
        ) : <p className="empty-state">Select a task to inspect its saved plan and progress.</p>}
      </div>
    </section>
  );
}
