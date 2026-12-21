import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Activity, AlertTriangle, RefreshCw, Save } from "lucide-react";
import { apiRequest, type UsageDashboardData, type UsageModel } from "../api";
import "../usage-dashboard.css";

const ROLE_LABELS: Record<string, string> = {
  simple: "Simple requests",
  general: "General requests",
  complex: "Complex requests",
  planning: "Task planning",
};

function money(value: string): string {
  return new Intl.NumberFormat(undefined, { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 6 }).format(Number(value || 0));
}

export function UsageDashboard() {
  const [dashboard, setDashboard] = useState<UsageDashboardData | null>(null);
  const [models, setModels] = useState<UsageModel[]>([]);
  const [daily, setDaily] = useState("0.00");
  const [monthly, setMonthly] = useState("0.00");
  const [perTask, setPerTask] = useState("0.00");
  const [maxOutput, setMaxOutput] = useState(2048);
  const [maxCalls, setMaxCalls] = useState(12);
  const [thresholds, setThresholds] = useState("50,75,90");
  const [roles, setRoles] = useState<Record<string, string>>({});
  const [fallbackModels, setFallbackModels] = useState<Record<string, string>>({});
  const [fallbackEnabled, setFallbackEnabled] = useState(false);
  const [complexityThreshold, setComplexityThreshold] = useState(900);
  const [priceDrafts, setPriceDrafts] = useState<Record<string, { input: string; output: string; cached: string; source: string }>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    const [usage, catalog] = await Promise.all([
      apiRequest<UsageDashboardData>("/api/v1/usage/dashboard"),
      apiRequest<{ items: UsageModel[] }>("/api/v1/usage/models"),
    ]);
    setDashboard(usage);
    setModels(Array.isArray(catalog.items) ? catalog.items : []);
    setDaily(usage.limits.daily_usd);
    setMonthly(usage.limits.monthly_usd);
    setPerTask(usage.limits.task_usd);
    setMaxOutput(usage.limits.max_output_tokens);
    setMaxCalls(usage.limits.max_model_calls_per_task);
    setThresholds((usage.limits.warning_thresholds ?? [50, 75, 90]).join(","));
    setRoles(usage.limits.role_models ?? {});
    setFallbackModels(usage.limits.fallback_models ?? {});
    setFallbackEnabled(Boolean(usage.limits.fallback_enabled));
    setComplexityThreshold(usage.limits.complexity_threshold);
    setPriceDrafts(Object.fromEntries((Array.isArray(catalog.items) ? catalog.items : []).map((model) => [model.id, {
      input: model.price?.input_usd_per_million ?? "",
      output: model.price?.output_usd_per_million ?? "",
      cached: model.price?.cached_input_usd_per_million ?? "0",
      source: model.price?.source_url ?? "",
    }])));
  }, []);

  useEffect(() => {
    void refresh().catch((reason: unknown) => setError(reason instanceof Error ? reason.message : "Usage data could not be loaded."));
  }, [refresh]);

  const usableModels = useMemo(() => models.filter((model) => model.enabled && model.configured), [models]);

  async function savePolicy(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const values = thresholds.split(",").map((value) => Number(value.trim()));
      await apiRequest<UsageDashboardData>("/api/v1/usage/policy", {
        method: "PATCH",
        body: JSON.stringify({
          daily_limit_usd: daily,
          monthly_limit_usd: monthly,
          task_limit_usd: perTask,
          max_output_tokens: maxOutput,
          max_model_calls_per_task: maxCalls,
          warning_thresholds: values,
          role_models: roles,
          fallback_models: fallbackModels,
          fallback_enabled: fallbackEnabled,
          complexity_threshold: complexityThreshold,
        }),
      });
      await refresh();
      setNotice("Local budget and routing policy saved. Provider limits are still not guaranteed hard caps.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The budget policy could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function updateModel(model: UsageModel, changes: Partial<UsageModel>): Promise<void> {
    setBusy(true);
    setError(null);
    try {
      const updated = await apiRequest<UsageModel>(`/api/v1/usage/models/${model.provider}/${encodeURIComponent(model.model_id)}`, {
        method: "PATCH",
        body: JSON.stringify({
          enabled: changes.enabled ?? model.enabled,
          roles: changes.roles ?? model.roles,
          capabilities: model.capabilities,
          max_context_tokens: model.max_context_tokens,
          max_output_tokens: changes.max_output_tokens ?? model.max_output_tokens,
        }),
      });
      setModels((current) => current.map((item) => item.id === updated.id ? { ...item, ...updated } : item));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Model settings could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function savePrice(model: UsageModel): Promise<void> {
    const draft = priceDrafts[model.id];
    if (!draft?.input || !draft.output || !draft.source) {
      setError("Enter input and output rates and an official pricing source URL before saving.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await apiRequest(`/api/v1/usage/pricing/${model.provider}/${encodeURIComponent(model.model_id)}`, {
        method: "PUT",
        body: JSON.stringify({
          input_usd_per_million: draft.input,
          output_usd_per_million: draft.output,
          cached_input_usd_per_million: draft.cached || "0",
          minimum_charge_usd: "0",
          source_url: draft.source,
          effective_from: new Date().toISOString(),
        }),
      });
      await refresh();
      setNotice(`A new effective-dated USD price was saved for ${model.label}.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The model price could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  function setPrice(modelId: string, field: "input" | "output" | "cached" | "source", value: string): void {
    setPriceDrafts((current) => ({ ...current, [modelId]: { ...current[modelId], [field]: value } }));
  }

  if (!dashboard) {
    return <section id="usage-dashboard" className="usage-card" aria-labelledby="usage-title"><p className="eyebrow">COST CONTROL</p><h2 id="usage-title">Usage & budgets</h2>{error ? <p role="alert" className="usage-error">{error}</p> : <p role="status">Loading local usage records…</p>}</section>;
  }

  const bar = (value: string, max: string) => Math.max(0, Math.min(100, Number(max) > 0 ? Number(value) / Number(max) * 100 : 0));

  return (
    <section id="usage-dashboard" className="usage-card" aria-labelledby="usage-title">
      <div className="usage-heading">
        <div><p className="eyebrow"><Activity aria-hidden="true" size={13} /> COST CONTROL</p><h2 id="usage-title">Usage & budgets</h2><p className="usage-subtitle">Local estimates and reservations · UTC accounting · USD</p></div>
        <button className="usage-refresh" disabled={busy} onClick={() => void refresh()} type="button"><RefreshCw aria-hidden="true" size={15} /> Refresh</button>
      </div>
      {!dashboard.configured && <div className="usage-callout"><AlertTriangle aria-hidden="true" size={18} /><p><strong>Provider calls are disabled.</strong> Set positive daily, monthly, and per-task budgets below to explicitly enable paid operations. A zero limit fails closed.</p></div>}
      {dashboard.warnings.length > 0 && <div className="usage-warnings" role="status">{dashboard.warnings.map((warning) => <p key={warning}><AlertTriangle aria-hidden="true" size={15} />{warning}</p>)}</div>}
      {error && <p className="usage-error" role="alert">{error}</p>}
      {notice && <p className="usage-notice" role="status">{notice}</p>}

      <div className="usage-metrics">
        <article><span>Today · estimated + pending</span><strong>{money(dashboard.today.used_usd)}</strong><div className="usage-meter"><span style={{ width: `${bar(dashboard.today.used_usd, dashboard.today.limit_usd)}%` }} /></div><small>{money(dashboard.today.remaining_usd)} remaining of {money(dashboard.today.limit_usd)}</small></article>
        <article><span>This month · estimated + pending</span><strong>{money(dashboard.month.used_usd)}</strong><div className="usage-meter"><span style={{ width: `${bar(dashboard.month.used_usd, dashboard.month.limit_usd)}%` }} /></div><small>{money(dashboard.month.remaining_usd)} remaining of {money(dashboard.month.limit_usd)}</small></article>
        <article><span>Confirmed charges</span><strong>{money(dashboard.month.confirmed_usd)}</strong><small>Provider-reported token usage is shown separately as an estimate.</small></article>
        <article><span>Pending / uncertain reservations</span><strong>{money(dashboard.month.pending_or_uncertain_usd)}</strong><small>Kept reserved until outcome or usage is reconciled.</small></article>
      </div>

      <form className="usage-policy-form" onSubmit={(event) => void savePolicy(event)}>
        <div className="usage-section-heading"><div><p className="eyebrow">EXPLICIT SPEND LIMITS</p><h3>Budget policy</h3></div></div>
        <p className="usage-help">Limits start at $0.00. No paid request runs until you set positive limits. Local accounting is an estimate, not a guarantee against final provider billing, taxes, or account-level charges.</p>
        <div className="usage-form-grid">
          <label>Daily limit (USD)<input min="0" max="10000" step="0.01" type="number" value={daily} onChange={(event) => setDaily(event.target.value)} /></label>
          <label>Monthly limit (USD)<input min="0" max="10000" step="0.01" type="number" value={monthly} onChange={(event) => setMonthly(event.target.value)} /></label>
          <label>Per-task / request limit (USD)<input min="0" max="10000" step="0.01" type="number" value={perTask} onChange={(event) => setPerTask(event.target.value)} /></label>
          <label>Max output tokens<input min="128" max="8192" step="128" type="number" value={maxOutput} onChange={(event) => setMaxOutput(Number(event.target.value))} /></label>
          <label>Max model calls per task<input min="1" max="100" step="1" type="number" value={maxCalls} onChange={(event) => setMaxCalls(Number(event.target.value))} /></label>
          <label>Warning thresholds (%)<input value={thresholds} onChange={(event) => setThresholds(event.target.value)} aria-describedby="warning-threshold-help" /><small id="warning-threshold-help">Comma-separated increasing percentages, such as 50,75,90.</small></label>
          <label>Complexity threshold (characters)<input min="100" max="20000" step="100" type="number" value={complexityThreshold} onChange={(event) => setComplexityThreshold(Number(event.target.value))} /></label>
        </div>

        <div className="usage-routing-grid">
          {Object.entries(ROLE_LABELS).map(([role, label]) => (
            <label key={role}>{label}<select value={roles[role] ?? ""} onChange={(event) => setRoles((current) => ({ ...current, [role]: event.target.value }))}>
              <option value="">Choose a model</option>
              {models.filter((model) => model.enabled && model.roles.includes(role)).map((model) => <option key={model.id} value={model.id}>{model.label} · {model.provider}{model.configured ? "" : " · not configured"}</option>)}
            </select></label>
          ))}
        </div>
        <label className="usage-checkbox"><input type="checkbox" checked={fallbackEnabled} onChange={(event) => setFallbackEnabled(event.target.checked)} /> Allow configured fallback on pre-output provider outages only</label>
        <p className="usage-help">Fallback remains blocked unless an alternate below is configured, available, capability-compatible, privacy-eligible, priced, and within budget. Fallback never occurs after output has streamed.</p>
        <div className="usage-routing-grid">
          {Object.entries(ROLE_LABELS).map(([role, label]) => (
            <label key={`fallback-${role}`}>{label} fallback<select value={fallbackModels[role] ?? ""} onChange={(event) => setFallbackModels((current) => ({ ...current, [role]: event.target.value }))}>
              <option value="">No fallback</option>
              {usableModels.filter((model) => model.id !== roles[role] && model.roles.includes(role)).map((model) => <option key={model.id} value={model.id}>{model.label} · {model.provider}</option>)}
            </select></label>
          ))}
        </div>
        <button className="primary-button" disabled={busy} type="submit"><Save aria-hidden="true" size={15} /> Save budget policy</button>
      </form>

      <div className="usage-section-heading"><div><p className="eyebrow">PROVIDER REGISTRY</p><h3>Models, privacy & pricing</h3></div></div>
      <p className="usage-help">Keys are configured only in the backend environment. Gemini is available only after both its key and paid-billing confirmation are configured; the unpaid Gemini tier may use submitted content to improve products.</p>
      <div className="usage-model-list">
        {models.map((model) => {
          const draft = priceDrafts[model.id] ?? { input: "", output: "", cached: "0", source: "" };
          return <article className="usage-model" key={model.id}>
            <div className="usage-model-heading"><div><h4>{model.label}</h4><span>{model.provider}:{model.model_id}</span></div><span className={`usage-provider-status${model.configured ? " is-ready" : ""}`}>{model.configured ? "Configured" : "Not configured"}</span></div>
            <p className="usage-privacy">{model.privacy_notice}</p>
            <div className="usage-model-controls">
              <label className="usage-checkbox"><input type="checkbox" checked={model.enabled} disabled={busy} onChange={(event) => void updateModel(model, { enabled: event.target.checked })} /> Enable model</label>
              <label>Max output tokens<input type="number" min="128" max="128000" value={model.max_output_tokens} disabled={busy} onChange={(event) => setModels((current) => current.map((item) => item.id === model.id ? { ...item, max_output_tokens: Number(event.target.value) } : item))} onBlur={() => void updateModel(model, { max_output_tokens: model.max_output_tokens })} /></label>
            </div>
            <details className="usage-price-editor">
              <summary>Configure role capabilities and dated pricing</summary>
              <fieldset><legend>Logical roles</legend>{Object.entries(ROLE_LABELS).map(([role, label]) => <label className="usage-checkbox" key={role}><input type="checkbox" checked={model.roles.includes(role)} disabled={busy} onChange={(event) => void updateModel(model, { roles: event.target.checked ? [...model.roles, role] : model.roles.filter((item) => item !== role) })} /> {label}</label>)}</fieldset>
              <fieldset><legend>Standard USD rates per 1M tokens</legend>
                <div className="usage-form-grid">
                  <label>Input rate<input type="number" min="0" step="0.000001" value={draft.input} onChange={(event) => setPrice(model.id, "input", event.target.value)} /></label>
                  <label>Output rate<input type="number" min="0" step="0.000001" value={draft.output} onChange={(event) => setPrice(model.id, "output", event.target.value)} /></label>
                  <label>Cached input rate<input type="number" min="0" step="0.000001" value={draft.cached} onChange={(event) => setPrice(model.id, "cached", event.target.value)} /></label>
                  <label>Official pricing source URL<input type="url" value={draft.source} onChange={(event) => setPrice(model.id, "source", event.target.value)} /></label>
                </div>
                {model.price && <small>Rate entered {new Date(model.price.recorded_at).toLocaleDateString()} · effective {new Date(model.price.effective_from).toLocaleDateString()} · not independently verified · <a href={model.price.source_url} target="_blank" rel="noreferrer">pricing source</a></small>}
                <button className="secondary-button" disabled={busy} onClick={() => void savePrice(model)} type="button">Save new effective-dated price</button>
              </fieldset>
            </details>
          </article>;
        })}
      </div>

      <div className="usage-breakdown-grid">
        <section aria-labelledby="provider-breakdown-title"><h3 id="provider-breakdown-title">Estimated by provider</h3>{dashboard.by_provider.length ? dashboard.by_provider.map((item) => <div className="usage-bar-row" key={item.provider}><span>{item.provider}</span><strong>{money(item.estimated_usd)}</strong></div>) : <p className="empty-state">No recorded usage yet.</p>}</section>
        <section aria-labelledby="model-breakdown-title"><h3 id="model-breakdown-title">Estimated by model</h3>{dashboard.by_model.length ? dashboard.by_model.map((item) => <div className="usage-bar-row" key={item.model}><span>{item.model}</span><strong>{money(item.estimated_usd)}</strong></div>) : <p className="empty-state">No recorded usage yet.</p>}</section>
        <section aria-labelledby="task-breakdown-title"><h3 id="task-breakdown-title">Most expensive tasks / requests</h3>{dashboard.most_expensive_tasks.length ? dashboard.most_expensive_tasks.map((item) => <div className="usage-bar-row" key={item.scope_id}><span>{item.scope_id}</span><strong>{money(item.estimated_usd)}</strong></div>) : <p className="empty-state">No recorded usage yet.</p>}</section>
      </div>

      <div className="usage-section-heading"><div><p className="eyebrow">AUDITABLE COST ESTIMATES</p><h3>Recent provider requests</h3></div></div>
      {dashboard.recent.length === 0 ? <p className="empty-state">No provider requests recorded.</p> : <div className="usage-table-wrap"><table className="usage-table"><thead><tr><th>When</th><th>Provider / model</th><th>Operation</th><th>Status</th><th>Tokens</th><th>Estimate / reservation</th></tr></thead><tbody>{dashboard.recent.map((record) => <tr key={record.id}><td>{new Date(record.created_at).toLocaleString()}</td><td>{record.provider} · {record.model_id}</td><td>{record.operation}</td><td>{record.status}{record.error_code ? ` · ${record.error_code}` : ""}</td><td>{record.input_tokens ?? "—"} / {record.output_tokens ?? "—"}</td><td>{money(record.estimated_usd || record.reserved_usd)}<small>{record.confirmed_usd ? ` · confirmed ${money(record.confirmed_usd)}` : ` · estimate: ${record.estimate_basis}`}</small></td></tr>)}</tbody></table></div>}
    </section>
  );
}
