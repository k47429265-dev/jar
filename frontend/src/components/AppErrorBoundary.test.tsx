import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppErrorBoundary } from "./AppErrorBoundary";


afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("AppErrorBoundary", () => {
  it("shows a recoverable error state when a child throws", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    function BrokenView(): never {
      throw new Error("render failure");
    }

    render(
      <AppErrorBoundary>
        <BrokenView />
      </AppErrorBoundary>,
    );

    expect(screen.getByRole("heading", { name: "JARVIS could not render this screen." })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Reload application" })).toBeTruthy();
  });
});
