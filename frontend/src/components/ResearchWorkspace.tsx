import { useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../api";
import "../research.css";

type ResearchSource = {
  title: string;
  url: string;
  content: string;
  published_date: string | null;
  retrieved_at: string;
  is_stale: boolean | null;
  score: number | null;
};

type ResearchResponse = {
  query: string;
  retrieved_at: string;
  sources: ResearchSource[];
  failure: string | null;
  report_markdown: string;
  current_research: boolean;
};

type ResearchStatus = { provider: string; configured: boolean; provider_url: string };

export function ResearchWorkspace() {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState<ResearchStatus | null>(null);
  const [result, setResult] = useState<ResearchResponse | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    void apiRequest<ResearchStatus>("/api/v1/research/status")
      .then((value) => { if (active) setStatus(value); })
      .catch(() => { if (active) setNotice("Research service status could not be loaded."); });
    return () => { active = false; };
  }, []);

  async function search(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setBusy(true);
    setNotice("");
    setResult(null);
    try {
      const response = await apiRequest<ResearchResponse>("/api/v1/research", {
        method: "POST",
        body: JSON.stringify({ query }),
      });
      setResult(response);
      if (response.failure) setNotice(response.failure);
      else if (!response.sources.length) setNotice("Search completed, but no usable source evidence was returned.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Research request failed.");
    } finally {
      setBusy(false);
    }
  }

  function downloadReport(): void {
    if (!result) return;
    const blob = new Blob([result.report_markdown], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `jarvis-research-${new Date(result.retrieved_at).toISOString().slice(0, 10)}.md`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return <section className="research-workspace" aria-labelledby="research-title">
    <header className="research-heading">
      <div><p className="eyebrow">CURRENT WEB SOURCES</p><h2 id="research-title">Web research</h2>
        <p>Search public web results and inspect dated evidence with links. Research results are kept separate from stored model knowledge.</p></div>
      {status && <span className={`research-provider${status.configured ? " is-ready" : ""}`} role="status">
        {status.configured ? `${status.provider} ready` : `${status.provider} not configured`}
      </span>}
    </header>
    <form className="research-search" onSubmit={(event) => void search(event)}>
      <label htmlFor="research-query">Research question</label>
      <p>Your question is sent to the configured Tavily Search API. Do not include private or sensitive information.</p>
      <textarea id="research-query" value={query} onChange={(event) => setQuery(event.target.value)} maxLength={500} required placeholder="What current information should I investigate?" />
      <button type="submit" disabled={busy || !query.trim() || status?.configured === false}>{busy ? "Searching public sources…" : "Research"}</button>
      {status?.configured === false && <p>Configure <code>JARVIS_TAVILY_API_KEY</code> on the backend to enable external search. No account or billing has been activated by this app.</p>}
    </form>
    {notice && <p className="research-notice" role="status">{notice}</p>}
    {result && <div className="research-results">
      <div className="research-results-heading"><div><h3>Evidence report</h3><p>Retrieved {new Date(result.retrieved_at).toLocaleString()} · {result.sources.length} source{result.sources.length === 1 ? "" : "s"}</p></div>
        <button type="button" onClick={downloadReport}>Download Markdown report</button></div>
      <p className="research-disclosure">Current search-provider evidence, not stored model knowledge. JARVIS does not independently verify source accuracy. Dates may be missing or stale; conflicting claims are not automatically resolved.</p>
      {result.sources.length > 0 ? <ol className="research-source-list">{result.sources.map((source, index) => <li key={`${source.url}-${index}`}>
        <article><h4><a href={source.url} target="_blank" rel="noopener noreferrer">{source.title}</a> <span className="research-citation">[{index + 1}]</span></h4>
          <p className="research-source-meta">{source.published_date ? `Published ${source.published_date}` : "Publication date unavailable"}{source.is_stale === true ? <strong className="research-stale"> · Stale (over 365 days)</strong> : source.is_stale === null && source.published_date ? " · Age not assessed" : ""} · Retrieved {new Date(source.retrieved_at).toLocaleDateString()}</p>
          <p className="research-evidence">{source.content}</p></article>
      </li>)}</ol> : <p>No sources collected.</p>}
      <details className="research-report-source"><summary>View generated Markdown report</summary><pre>{result.report_markdown}</pre></details>
    </div>}
  </section>;
}
