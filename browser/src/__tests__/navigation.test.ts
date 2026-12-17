import { readFile } from "node:fs/promises";
import { runInNewContext } from "node:vm";
import { afterEach, expect, it, vi } from "vitest";

const script = await readFile(
  new URL("../../public/app-health-log.js", import.meta.url),
  "utf8",
);
const origin = "https://posttrainllm.com";
const evidenceUrl =
  "https://github.com/PostTrainLLM/posttrainllm/blob/example/report.json";
const quickstart = origin + "/docs/quickstart/";

function setup(
  evidence = false,
  href = evidence ? evidenceUrl : quickstart,
  model = false,
) {
  vi.useFakeTimers();
  const track = vi.fn();
  const flush = vi.fn().mockResolvedValue(undefined);
  const flushForNavigation = vi.fn().mockResolvedValue(true);
  const appHealth = { track, flush, flushForNavigation };
  const assign = vi.fn();
  const querySelector = vi.fn();
  const fetch = vi.fn().mockResolvedValue({});
  const preventDefault = vi.fn();
  const handlers: Record<string, (event: unknown) => void> = {};
  const add =
    (key: string) => (type: string, handler: (event: unknown) => void) => {
      if (type === "click") handlers[key] = handler;
    };
  runInNewContext(script, {
    document: {
      querySelector,
      visibilityState: "visible",
      documentElement: { dataset: { telemetry: "enabled" } },
      getElementById: (id: string) =>
        evidence &&
        id === (model ? "model-check" : "pace-v8") && {
          addEventListener: add("exercise"),
        },
      addEventListener: add("generic"),
    },
    navigator: { userAgent: "Chrome" },
    window: { appHealth, URL, addEventListener: vi.fn() },
    location: { origin, href: origin + "/", pathname: "/", search: "", assign },
    URL,
    URLSearchParams,
    crypto,
    fetch,
    setTimeout,
    clearTimeout,
  });
  const anchor = {
    href,
    target: "",
    hasAttribute: vi.fn().mockReturnValue(false),
    getAttribute: (attr: string) =>
      attr === "data-log" ? "quickstart_opened" : null,
    closest: (query: string): unknown => {
      if (
        query === "a[href]" ||
        (evidence
          ? query ===
            (model
              ? "a[data-model-evidence][href]"
              : "[data-pace-evidence] a[href]")
          : query === "[data-log]")
      )
        return anchor;
      return null;
    },
  };
  function click(options = {}) {
    const event = {
      button: 0,
      isTrusted: true,
      target: anchor,
      preventDefault,
      ...options,
    };
    handlers.exercise?.(event);
    handlers.generic?.(event);
  }
  return {
    click,
    anchor,
    assign,
    querySelector,
    preventDefault,
    fetch,
    ...appHealth,
    appHealth,
  };
}

afterEach(() => {
  vi.useRealTimers();
});

it("flushes the model evidence event once and preserves the exact section", async () => {
  const href = origin + "/docs/factory/public-artifacts/#vibethinker-3b-mlx";
  const t = setup(true, href, true);
  t.click();
  expect(t.preventDefault).toHaveBeenCalledOnce();
  expect(t.assign).not.toHaveBeenCalled();
  await vi.runAllTimersAsync();
  expect(t.assign.mock.calls).toEqual([[href]]);
  expect(t.track.mock.calls).toEqual([["model_decision_evidence_opened"]]);
  expect(t.fetch).not.toHaveBeenCalled();
  expect(t.flushForNavigation).toHaveBeenCalledOnce();
});

it.each([true, false])(
  "hands off exactly once before navigating, evidence=%s",
  async (evidence) => {
    const t = setup(evidence);
    t.click();
    expect(t.preventDefault).toHaveBeenCalledOnce();
    expect(t.assign).not.toHaveBeenCalled();
    await vi.runAllTimersAsync();
    expect(t.assign.mock.calls).toEqual([
      [evidence ? evidenceUrl : quickstart],
    ]);
    expect(t.track.mock.calls).toEqual([
      [evidence ? "pace_router_evidence_opened" : "quickstart_opened"],
    ]);
    expect(t.fetch).toHaveBeenCalledTimes(evidence ? 0 : 1);
    expect(t.flushForNavigation).toHaveBeenCalledOnce();
    expect(t.flush).not.toHaveBeenCalled();
  },
);

it.each(["missing", "refused", "rejected", "throws"])(
  "flushes once on %s handoff",
  async (mode) => {
    const t = setup();
    if (mode === "missing")
      Reflect.deleteProperty(t.appHealth, "flushForNavigation");
    if (mode === "refused") t.flushForNavigation.mockResolvedValue(false);
    if (mode === "rejected") t.flushForNavigation.mockRejectedValue(Error());
    if (mode === "throws")
      t.flushForNavigation.mockImplementation(() => {
        throw Error();
      });
    t.flush.mockRejectedValue(Error());
    t.click();
    await vi.runAllTimersAsync();
    expect(t.flush).toHaveBeenCalledOnce();
    expect(t.assign.mock.calls).toEqual([[quickstart]]);
  },
);

it("bounds stalled handoff and ignores late refusal", async () => {
  const t = setup();
  let release!: (value: boolean) => void;
  t.flushForNavigation.mockReturnValue(
    new Promise<boolean>((resolve) => (release = resolve)),
  );
  t.click();
  await vi.advanceTimersByTimeAsync(199);
  expect(t.assign).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(1);
  expect(t.assign).toHaveBeenCalledOnce();
  release(false);
  await vi.runAllTimersAsync();
  expect(t.assign).toHaveBeenCalledOnce();
  expect(t.flush).not.toHaveBeenCalled();
});

it("leaves modified, cancelled, new-tab, download and fragment links native", () => {
  const t = setup();
  for (const event of [
    { button: 1 },
    { ctrlKey: true },
    { altKey: true },
    { shiftKey: true },
    { metaKey: true },
    { defaultPrevented: true },
  ])
    t.click(event);
  t.anchor.target = "_blank";
  t.click();
  t.anchor.target = "";
  t.anchor.hasAttribute.mockReturnValue(true);
  t.click();
  t.anchor.hasAttribute.mockReturnValue(false);
  t.anchor.href = origin + "/#test";
  t.click();
  expect(t.preventDefault).not.toHaveBeenCalled();
  expect(t.flushForNavigation).not.toHaveBeenCalled();
});

it("never blocks evidence when browser tracking is unavailable", () => {
  const t = setup(true, evidenceUrl);
  Reflect.deleteProperty(t.appHealth, "flushForNavigation");
  Reflect.deleteProperty(t.appHealth, "flush");
  t.click();
  expect(t.preventDefault).not.toHaveBeenCalled();
  expect(t.fetch).not.toHaveBeenCalled();
});

it("respects native referrer policy and non-web destinations", () => {
  const t = setup(true);
  t.anchor.hasAttribute.mockImplementation((name) => name === "referrerpolicy");
  t.click();
  expect(t.preventDefault).not.toHaveBeenCalled();
  const email = setup(false, "mailto:example@example.com");
  email.click();
  expect(email.preventDefault).not.toHaveBeenCalled();
});

it("leaves an unresponsive fallback after a single attempt", async () => {
  const t = setup();
  t.flushForNavigation.mockResolvedValue(false);
  t.flush.mockReturnValue(new Promise(() => {}));
  t.click();
  await vi.advanceTimersByTimeAsync(200);
  expect(t.flushForNavigation).toHaveBeenCalledOnce();
  expect(t.flush).toHaveBeenCalledOnce();
  expect(t.assign).toHaveBeenCalledOnce();
});

it.each([false, true])(
  "keeps noncancelable clicks and inherited target navigation native, evidence=%s",
  async (evidence) => {
    const t = setup(evidence);
    t.click({ cancelable: false });
    const inherited = setup(evidence);
    inherited.querySelector.mockReturnValue({ target: "_blank" });
    inherited.click();
    await vi.runAllTimersAsync();
    for (const link of [t, inherited]) {
      expect(link.preventDefault).not.toHaveBeenCalled();
      expect(link.flushForNavigation).not.toHaveBeenCalled();
      expect(link.assign).not.toHaveBeenCalled();
    }
  },
);
