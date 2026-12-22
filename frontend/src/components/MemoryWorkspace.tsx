import { useEffect, useState, type FormEvent } from "react";
import { apiRequest } from "../api";
import "../memory.css";

type MemoryItem = { id: string; category: string; scope_type: string; scope_id: string | null; content: string; created_at: string };
type DocumentItem = { id: string; filename: string; scope_type: string; scope_id: string | null; chunk_count: number };
type SearchHit = { document_id: string; filename: string; source_location: string; excerpt: string; score: number };

export function MemoryWorkspace() {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [query, setQuery] = useState("");
  const [memoryQuery, setMemoryQuery] = useState("");
  const [content, setContent] = useState("");
  const [category, setCategory] = useState("preference");
  const [editingMemoryId, setEditingMemoryId] = useState<string | null>(null);
  const [scopeType, setScopeType] = useState("user");
  const [scopeId, setScopeId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [hits, setHits] = useState<SearchHit[]>([]);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function reload(): Promise<void> {
    if (scopeType === "project" && !scopeId.trim()) {
      setMemories([]);
      setDocuments([]);
      return;
    }
    const queryPart = scopeType === "project" ? `?scope_type=project&scope_id=${encodeURIComponent(scopeId)}` : "";
    const [memoryPage, documentPage] = await Promise.all([
      apiRequest<{ items: MemoryItem[] }>(`/api/v1/memory${queryPart}`),
      apiRequest<{ items: DocumentItem[] }>(`/api/v1/knowledge/documents${queryPart}`),
    ]);
    setMemories(memoryPage.items);
    setDocuments(documentPage.items);
  }

  useEffect(() => { void reload().catch(() => setNotice("Could not load saved memory.")); }, [scopeType, scopeId]);

  async function saveMemory(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault(); setBusy(true); setNotice("");
    try {
      await apiRequest<MemoryItem>(
        editingMemoryId ? `/api/v1/memory/${editingMemoryId}` : "/api/v1/memory",
        {
          method: editingMemoryId ? "PATCH" : "POST",
          body: JSON.stringify(editingMemoryId
            ? { category, content }
            : { category, content, scope_type: scopeType, scope_id: scopeType === "project" ? scopeId : null }),
        },
      );
      setContent(""); setEditingMemoryId(null); await reload(); setNotice("Memory saved locally.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not save memory."); }
    finally { setBusy(false); }
  }

  async function upload(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault(); if (!file) return;
    setBusy(true); setNotice("");
    try {
      const params = new URLSearchParams({ filename: file.name, scope_type: scopeType });
      if (scopeType === "project") params.set("scope_id", scopeId);
      const response = await fetch(`/api/v1/knowledge/documents?${params}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file });
      if (!response.ok) throw new Error("Document could not be indexed. Check format and size (10 MiB max).");
      setFile(null); await reload(); setNotice("Document indexed locally.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Could not index document."); }
    finally { setBusy(false); }
  }

  async function searchMemories(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const params = new URLSearchParams({ q: memoryQuery });
    if (scopeType === "project") params.set("scope_type", "project");
    if (scopeType === "project") params.set("scope_id", scopeId);
    const result = await apiRequest<{ items: MemoryItem[] }>(`/api/v1/memory?${params}`);
    setMemories(result.items);
  }

  async function search(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault(); setNotice("");
    try {
      const params = new URLSearchParams({ q: query, scope_type: scopeType });
      if (scopeType === "project") params.set("scope_id", scopeId);
      const result = await apiRequest<{ items: SearchHit[] }>(`/api/v1/knowledge/search?${params}`);
      setHits(result.items);
      if (!result.items.length) setNotice("No matching indexed passages found.");
    } catch (error) { setNotice(error instanceof Error ? error.message : "Search failed."); }
  }

  async function remove(path: string): Promise<void> {
    await apiRequest<void>(path, { method: "DELETE" }); await reload();
  }

  return <section className="memory-workspace" id="memory-content" aria-labelledby="memory-title">
    <div className="memory-heading"><div><p className="eyebrow">LOCAL KNOWLEDGE</p><h2 id="memory-title">Memory & documents</h2><p>Only items you add here are saved as ordinary memories. Documents are chunked locally; questions retrieve relevant passages and source locations.</p></div></div>
    <label className="memory-scope">Scope <select value={scopeType} onChange={(event) => setScopeType(event.target.value)}><option value="user">Personal</option><option value="project">Project</option></select></label>
    {scopeType === "project" && <label className="memory-scope">Project ID <input value={scopeId} onChange={(event) => setScopeId(event.target.value)} placeholder="Project identifier" /></label>}
    <div className="memory-grid">
      <form className="memory-form" onSubmit={saveMemory}><h3>Remember something</h3><label>Category <select value={category} onChange={(event) => setCategory(event.target.value)}><option value="preference">Preference</option><option value="profile">Profile</option><option value="project">Project fact</option><option value="fact">Fact</option></select></label><label>Memory<textarea value={content} onChange={(event) => setContent(event.target.value)} maxLength={4000} required placeholder="For example: I prefer concise answers." /></label><button type="submit" disabled={busy || !content.trim() || (scopeType === "project" && !scopeId.trim())}>{editingMemoryId ? "Update memory" : "Save memory"}</button>
        {editingMemoryId && <button type="button" onClick={() => { setEditingMemoryId(null); setContent(""); }}>Cancel edit</button>}</form>
      <form className="memory-form" onSubmit={upload}><h3>Index a document</h3><p>TXT, Markdown, CSV, PDF, DOCX, and XLSX · up to 10 MiB</p><input type="file" accept=".txt,.md,.csv,.pdf,.docx,.xlsx" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /><button type="submit" disabled={busy || !file || (scopeType === "project" && !scopeId.trim())}>Upload and index</button></form>
    </div>
    <form className="memory-search" onSubmit={(event) => void searchMemories(event)}><label htmlFor="memory-query">Search saved memories</label><input id="memory-query" value={memoryQuery} onChange={(event) => setMemoryQuery(event.target.value)} maxLength={300} /><button type="submit" disabled={scopeType === "project" && !scopeId.trim()}>Search memories</button></form>
    <form className="memory-search" onSubmit={search}><label htmlFor="knowledge-query">Search indexed documents</label><input id="knowledge-query" value={query} onChange={(event) => setQuery(event.target.value)} maxLength={1000} required /><button type="submit">Search</button></form>
    {notice && <p role="status" className="memory-notice">{notice}</p>}
    {hits.length > 0 && <div className="memory-results"><h3>Search results</h3>{hits.map((hit, index) => <article key={`${hit.document_id}-${hit.source_location}-${index}`}><strong>{hit.filename} · {hit.source_location}</strong><p>{hit.excerpt}</p></article>)}</div>}
    <div className="memory-grid">
      <div className="memory-results"><h3>Saved memories</h3>{memories.length ? memories.map((item) => <article key={item.id}><strong>{item.category}{item.scope_id ? ` · ${item.scope_id}` : ""}</strong><p>{item.content}</p><button type="button" onClick={() => { setEditingMemoryId(item.id); setCategory(item.category); setContent(item.content); document.getElementById("memory-content")?.scrollIntoView({ behavior: "smooth" }); }}>Edit</button><button type="button" onClick={() => void remove(`/api/v1/memory/${item.id}`)}>Delete</button></article>) : <p>No explicit memories in this scope.</p>}</div>
      <div className="memory-results"><h3>Indexed documents</h3>{documents.length ? documents.map((item) => <article key={item.id}><strong>{item.filename}</strong><p>{item.chunk_count} indexed passages{item.scope_id ? ` · ${item.scope_id}` : ""}</p><button type="button" onClick={() => void remove(`/api/v1/knowledge/documents/${item.id}`)}>Delete index</button></article>) : <p>No documents in this scope.</p>}</div>
    </div>
  </section>;
}
