import { readFile } from "node:fs/promises";
import { runInNewContext } from "node:vm";
import { describe, expect, it, vi } from "vitest";

const script = await readFile(
  new URL("../../public/app-health-log.js", import.meta.url),
  "utf8",
);
const choice = "details:not([open]) > summary";
const evidence = "[data-pace-evidence] a[href]";
const download = 'a[download][href="/examples/router-budget.py"]';

function exercise(overrides: Record<string, unknown> = {}) {
  const track = vi.fn();
  const fetch = vi.fn();
  const listeners: Record<string, (event: unknown) => void> = {};
  const root = {
    addEventListener(name: string, fn: (event: unknown) => void) {
      listeners[name] = fn;
    },
  };
  const traffic = {
    origin: "https://posttrainllm.com",
    search: "",
    userAgent: "Chrome",
    telemetry: "enabled",
    visibilityState: "visible",
    ...overrides,
  };
  const appHealth = { track };
  runInNewContext(script, {
    window: { appHealth, addEventListener: vi.fn() },
    navigator: traffic,
    location: traffic,
    document: {
      visibilityState: traffic.visibilityState,
      documentElement: { dataset: traffic },
      getElementById: (id: string) => id === "pace-v8" && root,
      addEventListener: vi.fn(),
    },
    fetch,
    URLSearchParams,
  });
  function click(selector: string, options = {}) {
    listeners.click?.({
      isTrusted: true,
      target: { closest: (query: string) => selector === query },
      ...options,
    });
  }
  return { click, track, fetch };
}

describe("Pace exercise analytics", () => {
  it("makes at most three name-only tracker calls and no separate log request", () => {
    const { click, track, fetch } = exercise();
    click("pre");
    click("details[open] > summary");
    expect(track).not.toHaveBeenCalled();
    for (let i = 0; i < 20; i++) {
      click(choice);
      click(evidence);
      click(download);
    }
    expect(track.mock.calls).toEqual([
      ["pace_router_first_choice"],
      ["pace_router_evidence_opened"],
      ["pace_router_download_clicked"],
    ]);
    expect(fetch).not.toHaveBeenCalled();
  });

  it.each([
    { origin: "http://localhost:4321" },
    { origin: "https://preview.pages.dev" },
    { search: "?qa=1" },
    { webdriver: true },
    { userAgent: "Googlebot" },
    { telemetry: "disabled" },
    { visibilityState: "hidden" },
    { doNotTrack: "1" },
    { globalPrivacyControl: true },
  ])("excludes %o", (settings) => {
    const { click, track } = exercise(settings);
    click(choice);
    click(evidence);
    click(download);
    expect(track).not.toHaveBeenCalled();
  });

  it("ignores synthetic and canceled clicks and tolerates tracker failure", () => {
    const { click, track } = exercise();
    click(choice, { isTrusted: false });
    click(evidence, { defaultPrevented: true });
    expect(track).not.toHaveBeenCalled();
    track.mockImplementation(() => {
      throw new Error("unavailable");
    });
    expect(() => click(evidence)).not.toThrow();
  });
});
