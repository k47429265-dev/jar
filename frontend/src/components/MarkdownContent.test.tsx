import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import MarkdownContent from "./MarkdownContent";

afterEach(cleanup);

describe("MarkdownContent", () => {
  it("renders Markdown/code while blocking raw HTML and external image requests", async () => {
    const content = [
      "## A formatted answer",
      "",
      "```typescript",
      "const answer = 42;",
      "```",
      "",
      "![tracking pixel](https://example.invalid/pixel.png)",
      "",
      "<script>alert('not rendered')</script>",
    ].join("\n");
    const { container } = render(<MarkdownContent content={content} />);

    expect(screen.getByRole("heading", { name: "A formatted answer" })).toBeTruthy();
    expect(container.querySelector("pre code")?.textContent).toContain("const answer = 42;");
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByText("Image not loaded: tracking pixel")).toBeTruthy();
  });
});
