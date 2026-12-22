import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ProjectWorkspace } from "./ProjectWorkspace";

function jsonResponse(payload: unknown, status = 200): Response {
  return new Response(JSON.stringify(payload), { status, headers: { "Content-Type": "application/json" } });
}

afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("project development workflow", () => {
  it("reviews an AI proposal before applying generated files", async () => {
    const project = { id: "project-2", name: "Starter", description: "", instructions: "", updated_at: "2026-12-20T00:00:00Z" };
    const proposal = {
      plan: { project_name: "Greeting page", summary: "A simple welcome page.", template: "portfolio", architecture: "Static accessible HTML.", acceptance_checklist: ["Shows a greeting"], files: [{ path: "source/index.html", purpose: "Page markup", action: "create" }] },
      files: [{ path: "source/index.html", purpose: "Page markup", action: "create", content: "<!doctype html><h1>Hello</h1>", base_content: null, base_sha256: null }],
      execution_status: "not_executed",
      verification_status: "not_verified",
    };
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      void init;
      const url = new URL(String(input), "http://local.test");
      if (url.pathname === "/api/v1/projects") return jsonResponse({ items: [project] });
      if (url.pathname.endsWith("/tree")) return jsonResponse({ project, entries: [] });
      if (url.pathname.endsWith("/snapshots")) return jsonResponse({ items: [] });
      if (url.pathname.endsWith("/debug/history")) return jsonResponse({ items: [], max_attempts: 3 });
      if (url.pathname.endsWith("/development/propose")) return jsonResponse(proposal);
      if (url.pathname.endsWith("/development/apply")) return jsonResponse({ items: [{ path: "source/index.html" }], execution_status: "not_executed", verification_status: "not_verified" });
      if (url.pathname.endsWith("/executions")) return jsonResponse({ id: "execution-1", project_id: project.id, runtime: "python", operation: "test", status: "cleaned", created_at: "2026-12-20T00:00:00Z", expires_at: "2026-12-20T00:10:00Z", cost_estimate_usd: 0.01815, logs: "$ pytest\\n1 passed", exit_code: 0, error: null, preview_url: null, artifact_available: false }, 202);
      return jsonResponse({ detail: { message: "unexpected request" } }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);
    vi.spyOn(window, "confirm").mockReturnValue(true);

    render(<ProjectWorkspace />);
    await screen.findByRole("option", { name: "Starter" });
    fireEvent.change(screen.getByLabelText("Open project"), { target: { value: project.id } });
    await screen.findByRole("heading", { name: "Build or modify this project" });
    fireEvent.change(screen.getByLabelText("What should the software do?"), { target: { value: "Create a welcoming page." } });
    fireEvent.click(screen.getByRole("button", { name: "Generate proposal" }));

    expect(await screen.findByText("Architecture")).toBeTruthy();
    expect(screen.getByText("Generated code status: not executed · verification status: not verified.")).toBeTruthy();
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/development/apply"))).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Approve and apply these files" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/development/apply"))).toBe(true));
    expect(screen.getByText(/Public preview links are disabled by default/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Approve and run remotely" }));
    await screen.findByText(/cleaned/);
    const runRequest = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/executions"));
    expect(runRequest).toBeTruthy();
    expect(JSON.parse(String(runRequest?.[1]?.body))).toMatchObject({ runtime: "python", operation: "test", approved: true });
  });
});

it("requires review, snapshot-backed apply, and recorded checks for an automatic repair", async () => {
  const project = { id: "project-debug", name: "Debug me", description: "", instructions: "", updated_at: "2026-12-20T00:00:00Z" };
  const failed = { id: "execution-failed", project_id: project.id, runtime: "python", operation: "test", status: "failed", created_at: "2026-12-20T00:00:00Z", expires_at: "2026-12-20T00:10:00Z", cost_estimate_usd: 0.01815, logs: "AssertionError", exit_code: 1, error: "Remote command exited with status 1.", preview_url: null, artifact_available: false };
  const repair = {
    diagnosis: "The addition function subtracts its arguments.",
    failure: { category: "test_assertion_failure", summary: "Test failed: assertion failure.", diagnostic: "AssertionError", signature: "f".repeat(64), operation: "test", runtime: "python" },
    repairable_paths: ["source/math_utils.py"],
    files: [{ path: "source/math_utils.py", purpose: "Correct addition.", content: "def add(a, b): return a + b\n", base_content: "def add(a, b): return a - b\n", base_sha256: "a".repeat(64), action: "update" }],
    attempt: { attempt_id: "repair-1", attempt_number: 1, expected_checks: ["test"], runtime: "python", status: "proposed", validation_runs: {} },
    max_attempts: 3,
  };
  let runCount = 0;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    void init;
    const url = new URL(String(input), "http://local.test");
    if (url.pathname === "/api/v1/projects") return jsonResponse({ items: [project] });
    if (url.pathname.endsWith("/tree")) return jsonResponse({ project, entries: [] });
    if (url.pathname.endsWith("/snapshots")) return jsonResponse({ items: [] });
    if (url.pathname.endsWith("/debug/history")) return jsonResponse({ items: [], max_attempts: 3 });
    if (url.pathname.endsWith("/debug/propose")) return jsonResponse(repair);
    if (url.pathname.endsWith("/debug/apply")) return jsonResponse({ snapshot_id: "snapshot-repair", attempt: { ...repair.attempt, status: "applied" } });
    if (url.pathname.endsWith("/debug/validate")) return jsonResponse({ ...repair.attempt, status: "validated", snapshot_id: "snapshot-repair", all_checks_passed: true, validation_runs: { test: { result: "passed" } }, unchanged_failure: false, verification_status: "verified" });
    if (url.pathname.endsWith("/executions")) {
      runCount += 1;
      return jsonResponse(runCount === 1 ? failed : { ...failed, id: "execution-passed", status: "cleaned", logs: "1 passed", exit_code: 0, error: null }, 202);
    }
    return jsonResponse({ detail: { message: "unexpected request" } }, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  vi.spyOn(window, "confirm").mockReturnValue(true);

  render(<ProjectWorkspace />);
  await screen.findByRole("option", { name: "Debug me" });
  fireEvent.change(screen.getByLabelText("Open project"), { target: { value: project.id } });
  await screen.findByRole("heading", { name: "Build or modify this project" });
  fireEvent.click(screen.getByRole("button", { name: "Approve and run remotely" }));
  await screen.findByText(/failed/);
  fireEvent.click(screen.getByRole("button", { name: "Diagnose failure and propose a repair" }));
  expect(await screen.findByText("The addition function subtracts its arguments.")).toBeTruthy();
  expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/debug/propose"))).toBe(true);

  fireEvent.click(screen.getByRole("button", { name: "Approve repair and snapshot" }));
  expect(await screen.findByText(/Snapshot snapshot-repair is available for recovery/)).toBeTruthy();
  expect(screen.getByText(/remains unexecuted\/unverified/)).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Approve and run remotely" }));
  await screen.findByText(/cleaned/);
  fireEvent.click(await screen.findByRole("button", { name: "Record this test validation result" }));
  expect(await screen.findByText("All required post-repair checks passed.")).toBeTruthy();
  const validateRequest = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/debug/validate"));
  expect(JSON.parse(String(validateRequest?.[1]?.body))).toMatchObject({ attempt_id: "repair-1", execution_id: "execution-passed" });
});
