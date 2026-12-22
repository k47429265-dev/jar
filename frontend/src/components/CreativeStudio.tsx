import { useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../api";
import "../creative.css";

type Artifact = {
  id: string; title: string; kind: string; filename: string; media_type: string; size_bytes: number;
  sha256: string; metadata: Record<string, unknown>; created_at: string; download_url: string;
};
type MediaJob = {
  id: string; kind: string; title: string; status: "queued" | "running" | "succeeded" | "failed" | "canceled";
  progress: number; error_code: string | null; error_message: string | null; artifact_id: string | null;
  provider_metadata: Record<string, unknown>; created_at: string; updated_at: string;
};
type CreativeStatus = {
  image_generation_enabled: boolean; image_provider_configured: boolean; image_model: string;
  image_cost_disclosure: string; video_generation_enabled: boolean;
};
type AssetKind = "markdown" | "docx" | "pptx" | "xlsx" | "pdf" | "chart" | "diagram" | "poster" | "image" | "image_edit";
const TYPES: Array<{ value: AssetKind; label: string }> = [
  { value: "markdown", label: "Markdown document" }, { value: "docx", label: "Word document (.docx)" },
  { value: "pptx", label: "Presentation (.pptx)" }, { value: "xlsx", label: "Spreadsheet (.xlsx)" },
  { value: "pdf", label: "PDF report" }, { value: "chart", label: "Bar chart (SVG)" },
  { value: "diagram", label: "Flow diagram (SVG)" }, { value: "poster", label: "Local poster image (PNG)" },
  { value: "image", label: "AI image generation" }, { value: "image_edit", label: "AI image edit" },
];
const DEFAULT_PAYLOADS: Record<AssetKind, string> = {
  markdown: JSON.stringify({ sections: [{ heading: "Overview", text: "Write your document content here.", level: 1 }] }, null, 2),
  docx: JSON.stringify({ sections: [{ heading: "Overview", text: "Write your document content here.", level: 1 }], tables: [] }, null, 2),
  pptx: JSON.stringify({ slides: [{ title: "Title slide", subtitle: "A concise subtitle", bullets: [] }, { title: "Key points", bullets: ["First point", "Second point"] }] }, null, 2),
  xlsx: JSON.stringify({ sheets: [{ name: "Data", headers: ["Category", "Value"], rows: [["Example", 42]] }] }, null, 2),
  pdf: JSON.stringify({ sections: [{ heading: "Overview", text: "Write your report content here.", level: 1 }], tables: [] }, null, 2),
  chart: JSON.stringify({ labels: ["North", "South", "East", "West"], values: [24, 18, 31, 12] }, null, 2),
  diagram: JSON.stringify({ nodes: ["Request", "Review", "Approve", "Complete"], edges: [{ from: "Request", to: "Review" }, { from: "Review", to: "Approve" }, { from: "Approve", to: "Complete" }] }, null, 2),
  poster: JSON.stringify({ subtitle: "A locally rendered, editable template poster", background: "#172554", foreground: "#ffffff", width: 1024, height: 1024 }, null, 2),
  image: JSON.stringify({ prompt: "Describe the image you want to create." }, null, 2),
  image_edit: JSON.stringify({ prompt: "Describe how the selected existing image should be edited." }, null, 2),
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KiB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MiB`;
}

export function CreativeStudio() {
  const [kind, setKind] = useState<AssetKind>("markdown");
  const [title, setTitle] = useState("Untitled asset");
  const [payloadText, setPayloadText] = useState(DEFAULT_PAYLOADS.markdown);
  const [sourceArtifactId, setSourceArtifactId] = useState("");
  const [paidAuthorized, setPaidAuthorized] = useState(false);
  const [status, setStatus] = useState<CreativeStatus | null>(null);
  const [jobs, setJobs] = useState<MediaJob[]>([]);
  const [artifacts, setArtifacts] = useState<Artifact[]>([]);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  async function reload(): Promise<void> {
    const [statusResponse, jobResponse, artifactResponse] = await Promise.all([
      apiRequest<CreativeStatus>("/api/v1/creative/status"),
      apiRequest<{ items: MediaJob[] }>("/api/v1/creative/jobs?limit=50"),
      apiRequest<{ items: Artifact[] }>("/api/v1/artifacts?limit=100"),
    ]);
    setStatus(statusResponse);
    setJobs(jobResponse.items);
    setArtifacts(artifactResponse.items);
  }

  useEffect(() => {
    void reload().catch(() => setNotice("Creative Studio could not load its local job and artifact registry."));
  }, []);

  useEffect(() => {
    if (!jobs.some((job) => job.status === "queued" || job.status === "running")) return;
    const timer = window.setInterval(() => { void reload().catch(() => undefined); }, 1500);
    return () => window.clearInterval(timer);
  }, [jobs]);

  function changeKind(next: AssetKind): void {
    setKind(next);
    setPayloadText(DEFAULT_PAYLOADS[next]);
    setPaidAuthorized(false);
    setNotice("");
  }

  async function create(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setNotice("");
    let payload: Record<string, unknown>;
    try {
      const parsed: unknown = JSON.parse(payloadText);
      if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) throw new Error("Payload must be a JSON object.");
      payload = parsed as Record<string, unknown>;
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Provide valid JSON asset content.");
      return;
    }
    if ((kind === "image" || kind === "image_edit") && !paidAuthorized) {
      setNotice("Confirm the external image-processing and possible API charge before submitting.");
      return;
    }
    setBusy(true);
    try {
      const job = await apiRequest<MediaJob>("/api/v1/creative/jobs", {
        method: "POST",
        body: JSON.stringify({ kind, title, payload, source_artifact_id: kind === "image_edit" ? sourceArtifactId : null, paid_authorized: paidAuthorized }),
      });
      setJobs((current) => [job, ...current]);
      setNotice("Creative task queued. The gallery will show a file only after generation succeeds.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Creative task could not be started.");
    } finally {
      setBusy(false);
      void reload().catch(() => undefined);
    }
  }

  async function cancel(job: MediaJob): Promise<void> {
    try {
      const updated = await apiRequest<MediaJob>(`/api/v1/creative/jobs/${job.id}/cancel`, { method: "POST" });
      setJobs((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (error) { setNotice(error instanceof Error ? error.message : "Task could not be canceled."); }
  }

  async function remove(artifact: Artifact): Promise<void> {
    if (confirmDeleteId !== artifact.id) { setConfirmDeleteId(artifact.id); return; }
    try {
      await apiRequest<void>(`/api/v1/artifacts/${artifact.id}`, { method: "DELETE" });
      setArtifacts((current) => current.filter((item) => item.id !== artifact.id));
      setNotice(`${artifact.filename} was deleted from local artifact storage.`);
    } catch (error) { setNotice(error instanceof Error ? error.message : "Artifact could not be deleted."); }
    finally { setConfirmDeleteId(null); }
  }

  const needsPaidConsent = kind === "image" || kind === "image_edit";
  const editableImages = artifacts.filter((artifact) => artifact.kind === "image" || artifact.kind === "image_edit" || artifact.kind === "poster");
  const activeJobs = jobs.filter((job) => job.status === "queued" || job.status === "running");

  return <section className="creative-studio" aria-labelledby="creative-title">
    <header className="creative-heading">
      <div><p className="eyebrow">LOCAL ASSETS · PROVIDERS OFF BY DEFAULT</p><h2 id="creative-title">Creative Studio</h2>
        <p>Create downloadable documents, structured slides, formatted workbooks, PDFs, charts, diagrams and local template posters. Image generation is optional and externally processed only after explicit authorization.</p></div>
      <span className="creative-local-status" role="status">{activeJobs.length} active task{activeJobs.length === 1 ? "" : "s"}</span>
    </header>
    <section className="creative-disclosure" aria-label="Creative provider status">
      <h3>Provider status</h3>
      <p>{status?.image_provider_configured ? `Image provider configured: ${status.image_model}.` : "AI image generation is disabled or not configured."} {status?.image_cost_disclosure}</p>
      <p>Video generation is intentionally unavailable until a reliable pre-task cost estimate and explicit authorization flow are implemented. No audio generation is included.</p>
    </section>
    <div className="creative-grid">
      <form className="creative-form" onSubmit={(event) => void create(event)}>
        <h3>Create an asset</h3>
        <label>Asset type<select value={kind} onChange={(event) => changeKind(event.target.value as AssetKind)}>{TYPES.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
        <label>Title<input value={title} onChange={(event) => setTitle(event.target.value)} maxLength={160} required /></label>
        {kind === "image_edit" && <label>Existing image artifact<select value={sourceArtifactId} onChange={(event) => { setSourceArtifactId(event.target.value); setPaidAuthorized(false); }} required><option value="">Choose a local image artifact</option>{editableImages.map((item) => <option key={item.id} value={item.id}>{item.title} · {item.filename}</option>)}</select></label>}
        <label>Structured content JSON<textarea className="creative-json-input" value={payloadText} onChange={(event) => { setPayloadText(event.target.value); if (needsPaidConsent) setPaidAuthorized(false); }} spellCheck={false} rows={14} required /></label>
        {needsPaidConsent && <div className="creative-paid-consent">
          <label><input type="checkbox" checked={paidAuthorized} onChange={(event) => setPaidAuthorized(event.target.checked)} disabled={!status?.image_provider_configured} /> I authorize sending this prompt{kind === "image_edit" ? " and selected image" : ""} to the configured image provider and accept possible API charges.</label>
          <p>Per-task consent is required. Image-generation charges vary by token usage; this app cannot guarantee or enforce an account-level hard billing cap. Review the provider pricing and account limits before enabling image generation.</p>
        </div>}
        <button className="creative-primary" type="submit" disabled={busy || !title.trim() || (needsPaidConsent && (!paidAuthorized || !status?.image_provider_configured)) || (kind === "image_edit" && !sourceArtifactId)}>{busy ? "Queuing…" : "Create asset"}</button>
      </form>
      <section className="creative-jobs" aria-labelledby="creative-jobs-title">
        <div className="creative-section-heading"><h3 id="creative-jobs-title">Recent tasks</h3><button type="button" onClick={() => void reload()} disabled={busy}>Refresh</button></div>
        {jobs.length ? <ul>{jobs.map((job) => <li key={job.id} className={`creative-job creative-job--${job.status}`}>
          <div className="creative-job-copy"><strong>{job.title}</strong><span>{job.kind.toUpperCase()} · {job.status} · {job.progress}%</span>{job.error_message && <p role="alert">{job.error_message}</p>}{job.artifact_id && <a href={`/api/v1/artifacts/${job.artifact_id}/download`}>Download generated asset</a>}</div>
          {(job.status === "queued" || job.status === "running") && <button type="button" onClick={() => void cancel(job)}>Cancel</button>}
        </li>)}</ul> : <p>No creative tasks yet.</p>}
      </section>
    </div>
    {notice && <p className="creative-notice" role="status">{notice}</p>}
    <section className="creative-gallery" aria-labelledby="creative-gallery-title">
      <div className="creative-section-heading"><div><h3 id="creative-gallery-title">Artifact gallery</h3><p>Registry metadata and local file bytes are stored separately under private application data.</p></div><button type="button" onClick={() => void reload()}>Refresh gallery</button></div>
      {artifacts.length ? <div className="artifact-grid">{artifacts.map((artifact) => <article className="artifact-card" key={artifact.id}>
        {(artifact.media_type.startsWith("image/") || artifact.media_type === "image/svg+xml") && <a className="artifact-preview" href={artifact.download_url} target="_blank" rel="noreferrer"><img src={artifact.download_url} alt={`Preview of ${artifact.title}`} loading="lazy" /></a>}
        <div className="artifact-card-body"><span className="artifact-kind">{artifact.kind}</span><h4>{artifact.title}</h4><p>{artifact.filename}</p><p>{formatBytes(artifact.size_bytes)} · {new Date(artifact.created_at).toLocaleString()}</p>
          {typeof artifact.metadata.provider === "string" && <p>Provider: {artifact.metadata.provider}{typeof artifact.metadata.model === "string" ? ` · ${artifact.metadata.model}` : ""}</p>}
          <div className="artifact-actions"><a href={artifact.download_url} download={artifact.filename}>Download</a><button type="button" onClick={() => void remove(artifact)}>{confirmDeleteId === artifact.id ? "Confirm delete" : "Delete"}</button>{confirmDeleteId === artifact.id && <button type="button" onClick={() => setConfirmDeleteId(null)}>Keep</button>}</div>
        </div>
      </article>)}</div> : <p className="creative-empty">No downloadable assets yet. Failed provider jobs do not create gallery entries.</p>}
    </section>
  </section>;
}
