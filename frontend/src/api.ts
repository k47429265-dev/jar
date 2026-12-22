export type Conversation = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

export type Message = {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  created_at: string;
  model_id?: string | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
};

export type Page<T> = {
  items: T[];
  limit: number;
  offset: number;
  has_more: boolean;
};

export type AppSettings = {
  theme: "system" | "light" | "dark";
  confirm_before_delete: boolean;
  updated_at: string;
};

export type ChatConfiguration = {
  configured: boolean;
  provider: string;
  models: Array<{
    id: string;
    provider: string;
    label: string;
    capabilities: string[];
    configured: boolean;
    privacy_class: string;
    privacy_notice: string;
  }>;
  default_model_id: string;
  budget_configured: boolean;
  fallback_enabled: boolean;
};

export type UsagePolicy = {
  daily_limit_usd: string;
  monthly_limit_usd: string;
  task_limit_usd: string;
  max_output_tokens: number;
  max_model_calls_per_task: number;
  warning_thresholds: number[];
  role_models: Record<string, string>;
  fallback_enabled: boolean;
  fallback_models: Record<string, string>;
  complexity_threshold: number;
};

export type UsageModel = {
  id: string;
  provider: string;
  model_id: string;
  label: string;
  roles: string[];
  capabilities: string[];
  privacy_class: string;
  privacy_notice: string;
  max_context_tokens: number;
  max_output_tokens: number;
  enabled: boolean;
  configured: boolean;
  price: null | {
    input_usd_per_million: string;
    output_usd_per_million: string;
    cached_input_usd_per_million: string;
    source_url: string;
    effective_from: string;
    effective_until: string | null;
    recorded_at: string;
  };
};

export type UsageDashboardData = {
  configured: boolean;
  currency: "USD";
  limits: {
    daily_usd: string;
    monthly_usd: string;
    task_usd: string;
    max_output_tokens: number;
    max_model_calls_per_task: number;
    warning_thresholds: number[];
    fallback_enabled: boolean;
    role_models: Record<string, string>;
    fallback_models: Record<string, string>;
    complexity_threshold: number;
  };
  today: { confirmed_usd: string; estimated_usd: string; pending_or_uncertain_usd: string; used_usd: string; remaining_usd: string; limit_usd: string };
  month: { confirmed_usd: string; estimated_usd: string; pending_or_uncertain_usd: string; used_usd: string; remaining_usd: string; limit_usd: string };
  warnings: string[];
  by_provider: Array<{ provider: string; estimated_usd: string }>;
  by_model: Array<{ model: string; estimated_usd: string }>;
  most_expensive_tasks: Array<{ scope_id: string; estimated_usd: string }>;
  recent: Array<{
    id: string;
    provider: string;
    model_id: string;
    operation: string;
    task_id: string | null;
    conversation_id: string | null;
    status: string;
    input_tokens: number | null;
    output_tokens: number | null;
    estimated_usd: string;
    confirmed_usd: string | null;
    reserved_usd: string;
    currency: string;
    latency_ms: number | null;
    error_code: string | null;
    estimate_basis: string;
    created_at: string;
  }>;
};

export type ChatStreamError = {
  code: string;
  message: string;
  incomplete?: boolean;
};

export type ToolApprovalRequest = {
  approval_id: string;
  tool: string;
  summary: string;
  expires_at: string;
};

export type ToolActivity = {
  tool: string;
  status: "completed" | "approval_required" | "denied" | "failed";
  summary?: string;
  message?: string;
  result?: Record<string, unknown>;
};

export type AgentTaskStatus =
  | "queued" | "planning" | "running" | "paused" | "waiting_for_approval"
  | "waiting_for_input" | "verifying" | "completed" | "failed"
  | "cancel_requested" | "canceled" | "reconciliation_required";

export type AgentTaskSummary = {
  id: string;
  conversation_id: string | null;
  request: string;
  model_id: string;
  status: AgentTaskStatus;
  current_operation: string | null;
  created_at: string;
  updated_at: string;
};

export type AgentTaskStep = {
  id: string;
  ordinal: number;
  title: string;
  description: string;
  tool_name: string;
  status: string;
  attempts: number;
  result_summary: string | null;
  error_code: string | null;
  error_message: string | null;
  verified: boolean;
  depends_on: string[];
  approval: { id: string; summary: string; status: string; expires_at: string } | null;
};

export type AgentTaskEvent = {
  id: number;
  event_type: string;
  message: string;
  step_id: string | null;
  created_at: string;
};

export type AgentTaskDetail = AgentTaskSummary & {
  result_summary: string | null;
  pending_question: string | null;
  completed_at: string | null;
  steps: AgentTaskStep[];
  events: AgentTaskEvent[];
};

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers });
  if (!response.ok) {
    throw new Error(await responseMessage(response));
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

async function responseMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (
      typeof body === "object" &&
      body !== null &&
      "message" in body &&
      typeof body.message === "string"
    ) {
      return body.message;
    }
    if (
      typeof body === "object" &&
      body !== null &&
      "detail" in body &&
      typeof body.detail === "object" &&
      body.detail !== null &&
      "message" in body.detail &&
      typeof body.detail.message === "string"
    ) {
      return body.detail.message;
    }
  } catch {
    // Keep the error generic if the local API did not return JSON.
  }
  return "The local service could not complete the request.";
}

export async function streamChat(
  conversationId: string,
  payload: { content: string; model_id: string; private_mode?: boolean; project_id?: string | null },
  signal: AbortSignal,
  handlers: {
    onStart: () => void;
    onDelta: (text: string) => void;
    onComplete: (message: Message) => void;
    onError: (error: ChatStreamError) => void;
    onToolApproval?: (approval: ToolApprovalRequest) => void;
    onToolActivity?: (activity: ToolActivity) => void;
  },
): Promise<void> {
  const response = await fetch(`/api/v1/conversations/${conversationId}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(payload),
    signal,
  });
  if (!response.ok) throw new Error(await responseMessage(response));
  if (!response.body) throw new Error("Streaming is not supported by this browser.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  let receivedStart = false;
  let receivedComplete = false;
  let receivedError = false;

  function dispatch(block: string): void {
    let eventName = "message";
    const data: string[] = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) eventName = line.slice(6).trim();
      if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
    }
    if (!data.length) return;
    const parsed: unknown = JSON.parse(data.join("\n"));
    if (eventName === "start" && !receivedStart) {
      receivedStart = true;
      handlers.onStart();
    } else if (eventName === "delta" && typeof parsed === "object" && parsed !== null && "text" in parsed) {
      if (typeof parsed.text === "string") handlers.onDelta(parsed.text);
    } else if (
      eventName === "completed" &&
      typeof parsed === "object" &&
      parsed !== null &&
      "message" in parsed
    ) {
      receivedComplete = true;
      handlers.onComplete(parsed.message as Message);
    } else if (eventName === "tool_approval" && typeof parsed === "object" && parsed !== null) {
      handlers.onToolApproval?.(parsed as ToolApprovalRequest);
    } else if (eventName === "tool_activity" && typeof parsed === "object" && parsed !== null) {
      handlers.onToolActivity?.(parsed as ToolActivity);
    } else if (eventName === "error" && typeof parsed === "object" && parsed !== null) {
      receivedError = true;
      handlers.onError(parsed as ChatStreamError);
    }
  }

  try {
    while (true) {
      const { value, done } = await reader.read();
      pending += decoder.decode(value, { stream: !done }).replace(/\r\n/g, "\n");
      const blocks = pending.split("\n\n");
      pending = blocks.pop() ?? "";
      for (const block of blocks) dispatch(block);
      if (done) break;
    }
    if (pending.trim()) dispatch(pending);
    if (!signal.aborted && !receivedComplete && !receivedError) {
      // A clean EOF without a terminal event is interrupted, never a successful answer.
      handlers.onError({
        code: "response_incomplete",
        message: "The response stream ended before completion. The partial draft was not saved.",
        incomplete: receivedStart,
      });
    }
  } finally {
    reader.releaseLock();
  }
}
