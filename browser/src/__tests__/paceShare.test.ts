import { afterEach, describe, expect, it, vi } from "vitest";
import { enablePaceShare, paceSummary } from "../lib/pace-share";
import { educationContent } from "../data/education-content";

function setup() {
  const button = new EventTarget();
  const span = { textContent: "" };
  const textarea = { hidden: true, value: "", focus: vi.fn(), select: vi.fn() };
  const panel = {
    hidden: true,
    querySelector: (name: "button" | "span" | "textarea") =>
      ({ button, span, textarea })[name],
  };
  enablePaceShare(panel as unknown as HTMLElement);
  return { button, span, textarea, panel };
}

afterEach(() => vi.unstubAllGlobals());

describe("Pace result sharing", () => {
  it("writes only the public benchmark on explicit activation", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    vi.stubGlobal("location", { href: "https://example.org/?private=secret" });
    const { button, panel, span, textarea } = setup();
    expect(panel.hidden).toBe(false);
    expect(writeText).not.toHaveBeenCalled();
    button.dispatchEvent(new Event("click"));
    await Promise.resolve();
    expect(writeText.mock.calls).toEqual([[paceSummary]]);
    expect(summaryLink()).toBe(
      "https://posttrainllm.com/evaluate-local-llm#pace-v8",
    );
    expect(paceSummary.length).toBeLessThanOrEqual(280);
    expect(paceSummary).not.toContain("secret");
    expect(span.textContent).toContain("copied");
    expect(textarea.hidden).toBe(true);
  });

  it("selects the same text for manual copy when clipboard access fails", async () => {
    const writeText = vi
      .fn()
      .mockRejectedValueOnce(new Error("denied"))
      .mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { clipboard: { writeText } });
    const { button, textarea, span } = setup();
    button.dispatchEvent(new Event("click"));
    await Promise.resolve();
    expect(textarea.hidden).toBe(false);
    expect(textarea.value).toBe(paceSummary);
    expect(textarea.select).toHaveBeenCalledOnce();
    expect(span.textContent).not.toContain("copied");
    button.dispatchEvent(new Event("click"));
    await Promise.resolve();
    expect(textarea.hidden).toBe(true);
  });
});

function summaryLink() {
  const link = new URL(paceSummary.split("\n").at(-1)!);
  expect(educationContent[link.pathname].html).toContain(
    `id="${link.hash.slice(1)}"`,
  );
  return link.href;
}
