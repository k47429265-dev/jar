import { lazy, Suspense, useEffect, useState } from "react";
import { Activity, BookOpen, Command, FolderKanban, Gauge, MessageSquareText, PanelLeftClose, PanelLeftOpen, Search, Settings, Sparkles } from "lucide-react";

import { ConversationWorkspace } from "./components/ConversationWorkspace";
import { UsageDashboard } from "./components/UsageDashboard";

const ProjectWorkspace = lazy(() => import("./components/ProjectWorkspace").then((module) => ({ default: module.ProjectWorkspace })));
const MemoryWorkspace = lazy(() => import("./components/MemoryWorkspace").then((module) => ({ default: module.MemoryWorkspace })));
const ResearchWorkspace = lazy(() => import("./components/ResearchWorkspace").then((module) => ({ default: module.ResearchWorkspace })));
const CreativeStudio = lazy(() => import("./components/CreativeStudio").then((module) => ({ default: module.CreativeStudio })));

type ApiState = "checking" | "online" | "offline";
type Theme = "system" | "light" | "dark";

function isHealthResponse(value: unknown): value is { status: "ok" } {
  return typeof value === "object" && value !== null && "status" in value && value.status === "ok";
}

function storedBoolean(key: string, fallback: boolean): boolean {
  try {
    const value = window.localStorage.getItem(key);
    return value === null ? fallback : value === "true";
  } catch {
    return fallback;
  }
}

export function App() {
  const [apiState, setApiState] = useState<ApiState>("checking");
  const [attempt, setAttempt] = useState(0);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [lowResource, setLowResource] = useState(() => storedBoolean("jarvis-low-resource", false));
  const [theme, setTheme] = useState<Theme>("system");
  const [activeSection, setActiveSection] = useState("overview");
  const [projectsVisited, setProjectsVisited] = useState(false);
  const [memoryVisited, setMemoryVisited] = useState(false);
  const [researchVisited, setResearchVisited] = useState(false);
  const [creativeVisited, setCreativeVisited] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    async function checkApi(): Promise<void> {
      setApiState("checking");
      try {
        const response = await fetch("/api/v1/health", { signal: controller.signal });
        if (!response.ok || !isHealthResponse(await response.json())) throw new Error("Health endpoint unavailable");
        setApiState("online");
      } catch {
        if (!controller.signal.aborted) setApiState("offline");
      }
    }
    void checkApi();
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.lowResource = String(lowResource);
    try { window.localStorage.setItem("jarvis-low-resource", String(lowResource)); } catch { /* storage can be disabled */ }
  }, [lowResource]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent): void {
      if (!(event.ctrlKey || event.metaKey) || !event.shiftKey || event.altKey) return;
      if (event.key.toLowerCase() === "n") {
        event.preventDefault();
        document.getElementById("new-conversation-title")?.focus();
      } else if (event.key.toLowerCase() === "l") {
        event.preventDefault();
        document.getElementById("message-content")?.focus();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function navigate(section: string): void {
    setActiveSection(section);
    if (section === "projects") setProjectsVisited(true);
    if (section === "memory") setMemoryVisited(true);
    if (section === "research") setResearchVisited(true);
    if (section === "creative") setCreativeVisited(true);
    const target = section === "overview" ? "overview" : section === "usage" ? "usage-dashboard" : section === "projects" ? "projects" : section === "memory" ? "memory" : section === "research" ? "research" : section === "creative" ? "creative" : "conversations";
    window.requestAnimationFrame(() => document.getElementById(target)?.scrollIntoView?.({ behavior: lowResource ? "instant" : "smooth", block: "start" }));
    if (section === "settings") document.getElementById("appearance-setting")?.focus({ preventScroll: true });
  }

  return (
    <div className={`app-frame${sidebarCollapsed ? " app-frame--collapsed" : ""}`}>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="app-sidebar" aria-label="Application sidebar">
        <a className="brand" href="#overview" aria-label="JARVIS home" onClick={(event) => { event.preventDefault(); navigate("overview"); }}>
          <span className="brand-mark" aria-hidden="true">J</span><span className="brand-word">JARVIS</span>
        </a>
        <div className="sidebar-section-label">WORKSPACE</div>
        <nav className="primary-navigation" aria-label="Main navigation">
          <button aria-current={activeSection === "overview" ? "page" : undefined} className={`nav-item${activeSection === "overview" ? " is-active" : ""}`} onClick={() => navigate("overview")} type="button" title="Overview">
            <Activity aria-hidden="true" size={17} /><span>Overview</span>
          </button>
          <button aria-current={activeSection === "conversations" ? "page" : undefined} className={`nav-item${activeSection === "conversations" ? " is-active" : ""}`} onClick={() => navigate("conversations")} type="button" title="Conversations">
            <MessageSquareText aria-hidden="true" size={17} /><span>Conversations</span>
          </button>
          <button aria-current={activeSection === "projects" ? "page" : undefined} className={`nav-item${activeSection === "projects" ? " is-active" : ""}`} onClick={() => navigate("projects")} type="button" title="Project workspaces">
            <FolderKanban aria-hidden="true" size={17} /><span>Projects</span>
          </button>
          <button aria-current={activeSection === "memory" ? "page" : undefined} className={`nav-item${activeSection === "memory" ? " is-active" : ""}`} onClick={() => navigate("memory")} type="button" title="Memory and knowledge base">
            <BookOpen aria-hidden="true" size={17} /><span>Memory</span>
          </button>
          <button aria-current={activeSection === "research" ? "page" : undefined} className={`nav-item${activeSection === "research" ? " is-active" : ""}`} onClick={() => navigate("research")} type="button" title="Web research with citations">
            <Search aria-hidden="true" size={17} /><span>Research</span>
          </button>
          <button aria-current={activeSection === "creative" ? "page" : undefined} className={`nav-item${activeSection === "creative" ? " is-active" : ""}`} onClick={() => navigate("creative")} type="button" title="Creative Studio">
            <Sparkles aria-hidden="true" size={17} /><span>Creative Studio</span>
          </button>
          <button aria-current={activeSection === "usage" ? "page" : undefined} className={`nav-item${activeSection === "usage" ? " is-active" : ""}`} onClick={() => navigate("usage")} type="button" title="Usage and budgets">
            <Gauge aria-hidden="true" size={17} /><span>Usage & budgets</span>
          </button>
          <button aria-current={activeSection === "settings" ? "page" : undefined} className={`nav-item${activeSection === "settings" ? " is-active" : ""}`} onClick={() => navigate("settings")} type="button" title="Settings">
            <Settings aria-hidden="true" size={17} /><span>Settings</span>
          </button>
        </nav>
        <div className="sidebar-bottom">
          <div className={`sidebar-health sidebar-health--${apiState}`} aria-label={`Local API ${apiState}`}>
            <span className="status-dot" aria-hidden="true" />
            <span>{apiState === "checking" ? "Checking local API" : apiState === "online" ? "Local API connected" : "Local API unavailable"}</span>
            {apiState === "offline" && <button className="health-retry" onClick={() => setAttempt((value) => value + 1)} type="button">Retry</button>}
          </div>
          <button className="low-resource-toggle" aria-pressed={lowResource} onClick={() => setLowResource((value) => !value)} type="button">
            <Gauge aria-hidden="true" size={16} /><span>Low-resource mode</span><span className="toggle-state">{lowResource ? "On" : "Off"}</span>
          </button>
          <button className="collapse-sidebar" onClick={() => setSidebarCollapsed((value) => !value)} type="button" aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}>
            {sidebarCollapsed ? <PanelLeftOpen size={17} aria-hidden="true" /> : <PanelLeftClose size={17} aria-hidden="true" />}<span>{sidebarCollapsed ? "Expand" : "Collapse"}</span>
          </button>
        </div>
      </aside>

      <main className="app-main" id="main-content" tabIndex={-1}>
        <header className="topbar">
          <div className="breadcrumb"><span>Workspace</span><span aria-hidden="true">/</span><strong>{activeSection === "overview" ? "Overview" : activeSection === "settings" ? "Settings" : activeSection === "usage" ? "Usage & budgets" : activeSection === "projects" ? "Projects" : activeSection === "memory" ? "Memory" : activeSection === "research" ? "Research" : activeSection === "creative" ? "Creative Studio" : "Conversations"}</strong></div>
          <div className="topbar-actions"><span className="phase-label">PHASE 15 · CREATIVE STUDIO</span><span className="keyboard-hint"><Command aria-hidden="true" size={13} /> + ⇧ N</span><button className="mobile-low-resource" aria-pressed={lowResource} onClick={() => setLowResource((value) => !value)} type="button"><Gauge aria-hidden="true" size={15} /><span>Low-resource</span></button></div>
        </header>
        <div className="content-column">
          <section className="welcome" id="overview" aria-labelledby="welcome-title">
            <p className="eyebrow"><Sparkles aria-hidden="true" size={13} /> YOUR PRIVATE WORKSPACE</p>
            <h1 id="welcome-title">A thoughtful assistant, kept in your control.</h1>
            <p className="welcome-copy">Use privacy-gated model routing with explicit local spend limits. Conversations and usage stay in the local JARVIS database; project files stay in managed app storage.</p>
          </section>
          <section className="status-card" aria-labelledby="service-title">
            <div className="status-card-copy"><p className="eyebrow">SYSTEM CHECK</p><h2 id="service-title">Local API</h2><p className="service-detail">Connection to the versioned health endpoint</p></div>
            <div className="status-action"><p className={`connection-state connection-state--${apiState}`} role="status"><span className="status-dot" aria-hidden="true" />{apiState === "checking" ? "Checking service…" : apiState === "online" ? "Connected" : "Not connected"}</p>{apiState === "offline" && <button className="retry-button" onClick={() => setAttempt((value) => value + 1)} type="button">Retry connection</button>}</div>
          </section>
          {projectsVisited && <div id="projects" hidden={activeSection !== "projects"}><Suspense fallback={<p role="status">Loading project workspace…</p>}><ProjectWorkspace /></Suspense></div>}
          {activeSection !== "projects" && <>
            <div id="conversations" className="workspace-anchor"><ConversationWorkspace onThemeChange={setTheme} /></div>
            {memoryVisited && <div id="memory" hidden={activeSection !== "memory"}><Suspense fallback={<p role="status">Loading memory and knowledge base…</p>}><MemoryWorkspace /></Suspense></div>}
            {researchVisited && <div id="research" hidden={activeSection !== "research"}><Suspense fallback={<p role="status">Loading web research…</p>}><ResearchWorkspace /></Suspense></div>}
            {creativeVisited && <div id="creative" hidden={activeSection !== "creative"}><Suspense fallback={<p role="status">Loading Creative Studio…</p>}><CreativeStudio /></Suspense></div>}
            <UsageDashboard />
          </>}
          <footer className="footer-note"><span className="footer-indicator" aria-hidden="true" /><span>Local development · Provider credentials remain on the backend</span><span className="footer-shortcuts">⌘/Ctrl + Shift + N · New conversation&nbsp;&nbsp; | &nbsp;&nbsp;⌘/Ctrl + Shift + L · Focus chat</span></footer>
        </div>
      </main>
    </div>
  );
}
