import { useCallback, useEffect, useMemo, useState } from "react";
import { Archive, FileCode2, FolderOpen, GitCompareArrows, Plus, RotateCcw, Save, Search, Upload } from "lucide-react";
import "../project-workspace.css";

type Project = { id: string; name: string; description: string; instructions?: string; updated_at: string };
type ProposalFile = { path: string; purpose: string; action: "create" | "update"; content: string; base_content: string | null; base_sha256: string | null };
type DevelopmentProposal = { plan: { project_name: string; summary: string; template: string; architecture: string; acceptance_checklist: string[]; files: Array<{ path: string; purpose: string; action: "create" | "update" }> }; files: ProposalFile[]; execution_status: "not_executed"; verification_status: "not_verified" };
type Entry = { name: string; path: string; type: "directory" | "file"; size_bytes?: number; too_large?: boolean; children?: Entry[] };
type Tree = { project: Project; entries: Entry[]; max_file_bytes?: number };
type Snapshot = { id: string; label: string; created_at: string };
type EditorTab = { path: string; content: string; savedContent: string; tooLarge?: boolean };

async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try { const body = await response.json() as { detail?: { message?: string } }; message = body.detail?.message ?? message; } catch { /* response may be a ZIP */ }
    throw new Error(message);
  }
  return response.json() as Promise<T>;
}

function collectFiles(entries: Entry[]): Entry[] {
  return entries.flatMap((entry) => entry.type === "file" ? [entry] : collectFiles(entry.children ?? []));
}

export function ProjectWorkspace() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState("");
  const [tree, setTree] = useState<Tree | null>(null);
  const [tabs, setTabs] = useState<EditorTab[]>([]);
  const [activePath, setActivePath] = useState("");
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<Array<{ path: string; lines: number[] }>>([]);
  const [diff, setDiff] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [requirement, setRequirement] = useState("");
  const [projectInstructions, setProjectInstructions] = useState("");
  const [contextPaths, setContextPaths] = useState<string[]>([]);
  const [proposal, setProposal] = useState<DevelopmentProposal | null>(null);
  const [developmentStatus, setDevelopmentStatus] = useState("");

  const activeTab = tabs.find((tab) => tab.path === activePath);
  const allFiles = useMemo(() => collectFiles(tree?.entries ?? []), [tree]);

  const refreshProjects = useCallback(async () => {
    const result = await api<{ items: Project[] }>("/api/v1/projects");
    setProjects(result.items);
    if (projectId && !result.items.some((item) => item.id === projectId)) setProjectId("");
  }, [projectId]);

  const refreshProject = useCallback(async (id: string) => {
    if (!id) return;
    const [nextTree, nextSnapshots] = await Promise.all([
      api<Tree>(`/api/v1/projects/${id}/tree`),
      api<{ items: Snapshot[] }>(`/api/v1/projects/${id}/snapshots`),
    ]);
    setTree(nextTree);
    setProjectInstructions(nextTree.project.instructions ?? "");
    setSnapshots(nextSnapshots.items);
  }, []);

  useEffect(() => { void refreshProjects().catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Could not load projects.")); }, [refreshProjects]);
  useEffect(() => { setTabs([]); setActivePath(""); setDiff(""); setTree(null); setContextPaths([]); setProposal(null); setDevelopmentStatus(""); if (projectId) void refreshProject(projectId).catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Could not open project.")); }, [projectId, refreshProject]);

  function selectProject(nextId: string): void {
    const unsavedFiles = tabs.some((tab) => tab.content !== tab.savedContent);
    const unsavedInstructions = tree?.project.id === projectId && projectInstructions !== (tree.project.instructions ?? "");
    if ((unsavedFiles || unsavedInstructions || proposal) && !window.confirm("Discard unsaved project edits or the pending generated proposal before switching projects?")) return;
    setProjectId(nextId);
  }

  async function createProject(): Promise<void> {
    if (tabs.some((tab) => tab.content !== tab.savedContent) && !window.confirm("Creating a project will switch away from unsaved edits. Continue?")) return;
    const name = window.prompt("Project name");
    if (!name?.trim()) return;
    setBusy(true); setError("");
    try {
      const project = await api<Project>("/api/v1/projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim() }) });
      await refreshProjects(); setProjectId(project.id); setNotice(`Created ${project.name}.`);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not create project."); }
    finally { setBusy(false); }
  }

  async function openFile(entry: Entry): Promise<void> {
    if (entry.too_large) { setError(`“${entry.path}” is larger than the editor limit. It remains in the project and can be inspected outside the editor.`); return; }
    const existing = tabs.find((tab) => tab.path === entry.path);
    if (existing) { setActivePath(entry.path); return; }
    setError("");
    try {
      const file = await api<{ path: string; content: string }>(`/api/v1/projects/${projectId}/files?path=${encodeURIComponent(entry.path)}`);
      setTabs((current) => [...current, { path: file.path, content: file.content, savedContent: file.content }]); setActivePath(file.path);
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not open this file."); }
  }

  function updateDraft(content: string): void {
    setTabs((current) => current.map((tab) => tab.path === activePath ? { ...tab, content } : tab));
  }

  async function saveTab(): Promise<void> {
    if (!activeTab) return;
    setBusy(true); setError("");
    try {
      await api(`/api/v1/projects/${projectId}/files?path=${encodeURIComponent(activeTab.path)}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content: activeTab.content }) });
      setTabs((current) => current.map((tab) => tab.path === activePath ? { ...tab, savedContent: tab.content } : tab));
      await Promise.all([refreshProject(projectId), refreshProjects()]); setNotice("File saved.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not save file."); }
    finally { setBusy(false); }
  }

  async function createFile(): Promise<void> {
    const raw = window.prompt("New file path (under source/, tests/, or documentation/)", "source/new-file.py");
    if (!raw?.trim()) return;
    setBusy(true); setError("");
    try {
      await api(`/api/v1/projects/${projectId}/files?path=${encodeURIComponent(raw.trim())}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content: "" }) });
      await refreshProject(projectId); const entry = { name: raw.split("/").at(-1) ?? raw, path: raw, type: "file" as const, size_bytes: 0 }; await openFile(entry); setNotice("File created.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not create file."); }
    finally { setBusy(false); }
  }

  async function search(): Promise<void> {
    if (!query.trim()) { setMatches([]); return; }
    try { const result = await api<{ items: Array<{ path: string; lines: number[] }> }>(`/api/v1/projects/${projectId}/search?q=${encodeURIComponent(query)}&limit=50`); setMatches(result.items); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Search failed."); }
  }

  async function makeSnapshot(): Promise<void> {
    if (tabs.some((tab) => tab.content !== tab.savedContent)) { setError("Save open edits before creating a snapshot."); return; }
    const label = window.prompt("Snapshot label", "Checkpoint"); if (label === null) return;
    try { await api(`/api/v1/projects/${projectId}/snapshots`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ label }) }); await refreshProject(projectId); setNotice("Snapshot created."); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not create snapshot."); }
  }

  async function restore(snapshot: Snapshot): Promise<void> {
    if (!window.confirm(`Restore “${snapshot.label || "snapshot"}”? Saved current project files will be kept as a rollback snapshot first. Any unsaved editor drafts will be discarded.`)) return;
    try { await api(`/api/v1/projects/${projectId}/snapshots/${snapshot.id}/restore`, { method: "POST" }); setTabs([]); setActivePath(""); await refreshProject(projectId); setNotice("Snapshot restored. A rollback snapshot was retained."); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not restore snapshot."); }
  }

  async function compare(): Promise<void> {
    if (!activeTab) return;
    try { const result = await api<{ diff: string }>(`/api/v1/projects/${projectId}/compare?path=${encodeURIComponent(activeTab.path)}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ content: activeTab.content }) }); setDiff(result.diff || "No differences from the saved file."); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Could not compare file."); }
  }

  async function saveProjectInstructions(): Promise<void> {
    if (!projectId) return;
    setBusy(true); setError("");
    try {
      await api(`/api/v1/projects/${projectId}/instructions`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ instructions: projectInstructions }) });
      setNotice("Project instructions saved.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not save project instructions."); }
    finally { setBusy(false); }
  }

  async function generateProposal(): Promise<void> {
    if (!projectId || !requirement.trim()) return;
    if (tabs.some((tab) => contextPaths.includes(tab.path) && tab.content !== tab.savedContent)) {
      setError("Save or discard unsaved edits in selected context files before generating a proposal.");
      return;
    }
    setBusy(true); setError(""); setProposal(null);
    setDevelopmentStatus("Analyzing requirements, selecting a template, and preparing a validated file manifest…");
    try {
      const result = await api<DevelopmentProposal>(`/api/v1/projects/${projectId}/development/propose`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ requirement, context_paths: contextPaths, project_instructions: projectInstructions }),
      });
      setProposal(result);
      setDevelopmentStatus(`Proposal ready: ${result.files.length} files generated in bounded groups. Review each change before applying.`);
    } catch (cause) {
      setDevelopmentStatus("");
      setError(cause instanceof Error ? cause.message : "Could not generate a project proposal.");
    } finally { setBusy(false); }
  }

  async function applyProposal(): Promise<void> {
    if (!proposal || !projectId) return;
    if (tabs.some((tab) => tab.content !== tab.savedContent)) {
      setError("Save or discard unsaved editor changes before applying generated files.");
      return;
    }
    const updates = proposal.files.filter((file) => file.action === "update").length;
    const warning = updates ? ` This will update ${updates} selected existing file(s).` : "";
    if (!window.confirm(`Apply the ${proposal.files.length} reviewed generated file(s)?${warning} No generated code will be executed.`)) return;
    setBusy(true); setError("");
    try {
      await api(`/api/v1/projects/${projectId}/development/apply`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ files: proposal.files }),
      });
      setTabs((current) => current.map((tab) => {
        const changed = proposal.files.find((file) => file.path === tab.path);
        return changed ? { ...tab, content: changed.content, savedContent: changed.content } : tab;
      }));
      setProposal(null); setDevelopmentStatus("Files applied. Generated code was not executed or verified.");
      await Promise.all([refreshProject(projectId), refreshProjects()]);
      setNotice("Approved files applied to this project workspace.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not apply generated files."); }
    finally { setBusy(false); }
  }

  async function exportZip(): Promise<void> {
    if (tabs.some((tab) => tab.content !== tab.savedContent) && !window.confirm("ZIP export contains saved files only. Export without unsaved edits?")) return;
    try {
      const response = await fetch(`/api/v1/projects/${projectId}/export`);
      if (!response.ok) throw new Error("Project export failed.");
      const url = URL.createObjectURL(await response.blob()); const anchor = document.createElement("a"); anchor.href = url; anchor.download = `project-${projectId}.zip`; anchor.click(); URL.revokeObjectURL(url); setNotice("Project export downloaded.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not export project."); }
  }

  async function importZip(file?: File): Promise<void> {
    if (!file) return;
    if (tabs.some((tab) => tab.content !== tab.savedContent) && !window.confirm("Importing a project will switch away from unsaved edits. Continue?")) return;
    const name = window.prompt("Name for imported project", file.name.replace(/\.zip$/i, "")); if (!name?.trim()) return;
    setBusy(true); setError("");
    try {
      const project = await api<Project>(`/api/v1/projects/import?name=${encodeURIComponent(name.trim())}`, { method: "POST", headers: { "Content-Type": "application/zip" }, body: file });
      await refreshProjects(); setProjectId(project.id); setNotice("Project archive imported.");
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Could not import archive."); }
    finally { setBusy(false); }
  }

  return <section className="project-workspace" aria-labelledby="projects-title">
    <header className="project-header"><div><p className="eyebrow">PROJECT STUDIO</p><h2 id="projects-title">Project workspaces</h2><p>Isolated local files with explicit snapshots and project-only exports.</p></div><button type="button" className="project-primary" disabled={busy} onClick={() => void createProject()}><Plus size={16} aria-hidden="true" /> New project</button></header>
    {error && <p className="project-message project-message--error" role="alert">{error}</p>}{notice && <p className="project-message" role="status">{notice}</p>}
    <div className="project-toolbar"><label className="project-select-label">Open project<select aria-label="Open project" value={projectId} onChange={(event) => selectProject(event.target.value)}><option value="">Select a project…</option>{projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}</select></label>{projectId && <div className="project-actions"><button type="button" onClick={() => void createFile()}><Plus size={15} aria-hidden="true" /> File</button><button type="button" onClick={() => void makeSnapshot()}><Save size={15} aria-hidden="true" /> Snapshot</button><button type="button" onClick={() => void exportZip()}><Archive size={15} aria-hidden="true" /> Export ZIP</button><label className="project-action-button"><Upload size={15} aria-hidden="true" /> Import ZIP<input aria-label="Import project ZIP" type="file" accept=".zip,application/zip" onChange={(event) => { void importZip(event.currentTarget.files?.[0]); event.currentTarget.value = ""; }} /></label></div>}</div>
    {projectId && tree && <section className="development-panel" aria-labelledby="development-title">
      <div><p className="eyebrow">AI SOFTWARE DEVELOPMENT</p><h3 id="development-title">Build or modify this project</h3><p>Review requirements, architecture, checklist, and proposed files before applying. Generated code is never run here.</p><p>Generating sends your requirement, saved project instructions, and selected context files to the configured AI provider for inference. Review its privacy notice and avoid sensitive content.</p></div>
      <label>Project instructions<textarea value={projectInstructions} maxLength={4000} onChange={(event) => setProjectInstructions(event.target.value)} placeholder="Project-specific conventions, preferred libraries, or design constraints" /></label>
      <button type="button" disabled={busy} onClick={() => void saveProjectInstructions()}>Store project instructions</button>
      <label>What should the software do?<textarea value={requirement} maxLength={12000} onChange={(event) => setRequirement(event.target.value)} placeholder="Describe a new project or a targeted change to this project…" /></label>
      <details><summary>Select existing files as project context ({contextPaths.length} selected)</summary><div className="development-context">{allFiles.map((entry) => <label key={entry.path}><input type="checkbox" disabled={entry.too_large} checked={contextPaths.includes(entry.path)} onChange={(event) => setContextPaths((current) => event.target.checked ? [...current, entry.path] : current.filter((path) => path !== entry.path))} />{entry.path}{entry.too_large && " (too large)"}</label>)}</div></details>
      <button type="button" className="project-primary" disabled={busy || !requirement.trim()} onClick={() => void generateProposal()}>{busy ? "Preparing proposal…" : "Generate proposal"}</button>
      <ol className="development-progress" aria-label="Development workflow"><li className={proposal ? "is-complete" : busy ? "is-current" : ""}>Requirements and project context</li><li className={proposal ? "is-complete" : ""}>Architecture and acceptance checklist</li><li className={proposal ? "is-complete" : ""}>Validated manifest and grouped source generation</li><li className={proposal ? "is-current" : ""}>Review and approve proposed changes</li></ol>
      {developmentStatus && <p className="project-message" role="status">{developmentStatus}</p>}
      {proposal && <div className="development-proposal"><h4>{proposal.plan.project_name} · {proposal.plan.template.replaceAll("_", " ")}</h4><p>{proposal.plan.summary}</p><h5>Architecture</h5><p>{proposal.plan.architecture}</p><h5>Acceptance checklist</h5><ul>{proposal.plan.acceptance_checklist.map((item) => <li key={item}>{item}</li>)}</ul><h5>Proposed files</h5>{proposal.files.map((file) => <details className="proposal-file" key={file.path}><summary>{file.action === "update" ? "Update" : "Create"} · {file.path}</summary><p>{file.purpose}</p>{file.base_content !== null && <><strong>Before</strong><pre>{file.base_content}</pre></>}<strong>Proposed after</strong><pre>{file.content}</pre></details>)}<p className="project-message">Generated code status: not executed · verification status: not verified.</p><button type="button" className="project-primary" disabled={busy} onClick={() => void applyProposal()}>Approve and apply these files</button></div>}
    </section>}
    {projectId && tree && <div className="project-layout"><aside className="project-explorer" aria-label="Project explorer"><div className="project-pane-title"><FolderOpen size={15} aria-hidden="true" /> {tree.project.name}</div><div className="project-file-list">{allFiles.map((entry) => <button type="button" key={entry.path} className={`project-file${activePath === entry.path ? " is-active" : ""}`} onClick={() => void openFile(entry)} title={entry.too_large ? "Large file — editor unavailable" : entry.path}><FileCode2 size={14} aria-hidden="true" /><span>{entry.path}</span>{entry.too_large && <b>Large</b>}</button>)}</div><form className="project-search" onSubmit={(event) => { event.preventDefault(); void search(); }}><label htmlFor="project-search">Search files</label><div><input id="project-search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Text or filename" /><button type="submit" aria-label="Search project"><Search size={15} /></button></div></form>{matches.length > 0 && <ul className="project-search-results">{matches.map((item) => <li key={item.path}><button type="button" onClick={() => { const entry = allFiles.find((file) => file.path === item.path); if (entry) void openFile(entry); }}>{item.path}{item.lines.length ? ` · ${item.lines.join(", ")}` : ""}</button></li>)}</ul>}<div className="project-snapshots"><div className="project-pane-title">Snapshots</div>{snapshots.length ? snapshots.map((snapshot) => <div className="snapshot-row" key={snapshot.id}><span title={snapshot.created_at}>{snapshot.label || new Date(snapshot.created_at).toLocaleString()}</span><button type="button" aria-label={`Restore ${snapshot.label || "snapshot"}`} onClick={() => void restore(snapshot)}><RotateCcw size={14} /></button></div>) : <p>No snapshots yet.</p>}</div></aside>
      <div className="project-editor"><div className="editor-tabs" role="tablist" aria-label="Open files">{tabs.map((tab) => <button type="button" role="tab" aria-selected={activePath === tab.path} key={tab.path} onClick={() => setActivePath(tab.path)}>{tab.path.split("/").at(-1)}{tab.content !== tab.savedContent && <span aria-label="Unsaved changes"> ●</span>}<span className="tab-close" aria-label={`Close ${tab.path}`} onClick={(event) => { event.stopPropagation(); if (tab.content !== tab.savedContent && !window.confirm("Discard unsaved changes?")) return; setTabs((current) => current.filter((item) => item.path !== tab.path)); if (activePath === tab.path) setActivePath(tabs.find((item) => item.path !== tab.path)?.path ?? ""); }}>×</span></button>)}</div>{activeTab ? <><div className="editor-toolbar"><span>{activeTab.path}{activeTab.content !== activeTab.savedContent && <b>Unsaved</b>}</span><button type="button" onClick={() => void compare()}><GitCompareArrows size={14} /> Compare</button><button type="button" disabled={busy || activeTab.content === activeTab.savedContent} onClick={() => void saveTab()}><Save size={14} /> Save</button></div><textarea className="code-editor" aria-label={`Edit ${activeTab.path}`} spellCheck={false} value={activeTab.content} onChange={(event) => updateDraft(event.target.value)} /><p className="editor-limit">UTF-8 text · {new TextEncoder().encode(activeTab.content).length.toLocaleString()} bytes · limit {(tree.max_file_bytes ?? 262144).toLocaleString()} bytes</p>{diff && <pre className="project-diff" aria-label="File comparison">{diff}</pre>}</> : <div className="editor-empty"><FileCode2 size={26} aria-hidden="true" /><p>Choose a file to open it in the editor.</p><span>The code editor loads only when this workspace is opened.</span></div>}</div></div>}
    {!projectId && <div className="project-empty"><FolderOpen size={22} aria-hidden="true" /><p>Select an existing project or create one to get started.</p></div>}
  </section>;
}
