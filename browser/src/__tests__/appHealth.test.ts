import { readFile } from "node:fs/promises";
import { describe, expect, it } from "vitest";

const layout = await readFile(
  new URL("../layouts/Default.astro", import.meta.url),
  "utf8",
);
const landingPage = await readFile(
  new URL("../pages/index.astro", import.meta.url),
  "utf8",
);
const browserLogger = await readFile(
  new URL("../../public/app-health-log.js", import.meta.url),
  "utf8",
);

const kitchen = await readFile(
  new URL("../pages/articles/how-to-cook-an-llm.astro", import.meta.url),
  "utf8",
);

describe("App Health browser analytics", () => {
  it("loads the origin-bound tracker once behind the telemetry flag", () => {
    expect(layout.match(/health\.sassmaker\.com\/tracker\.js/g)).toHaveLength(
      1,
    );
    expect(layout).toContain(
      'data-key="ahk_pub_dbdf16dbbb0bf141edf166fb7a314d45760bb0cd061d3d8e0e30c70de1e620e6"',
    );
    expect(layout).toContain(
      'data-project="app-87fd048a-cbd2-4110-9609-be67389fd239"',
    );
    expect(layout).toContain(
      'data-endpoint="https://ingest.sassmaker.com/v1/browser"',
    );
  });

  it("enables browser events alone on the Kitchen without replay or browser logs", () => {
    expect(kitchen).toMatch(/telemetry=\{false\}\s+appHealthOnly/);
    expect(layout).toContain("(telemetry || appHealthOnly) && (");
    expect(layout).toContain(
      'telemetry && <script is:inline src="/app-health-log.js"',
    );
  });

  it("logs the homepage quickstart CTA through the shared browser logger", () => {
    expect(landingPage).toContain(`.home-workbench a[href="/docs/quickstart"]`);
    expect(landingPage).toContain(
      'setAttribute("data-log", "quickstart_opened")',
    );
    expect(landingPage).toContain(`.identity-actions a[href="/artifacts"]`);
    expect(landingPage).toContain(
      'setAttribute("data-log", "specialist_proof_opened")',
    );
    expect(browserLogger).toContain('closest("[data-log]")');
    expect(browserLogger).toContain("send(name, {");
    expect(browserLogger).toContain("appHealth.track(name)");
  });
});

it("counts only the first leaderboard Try without recording text or model details", async () => {
  const { runInNewContext } = await import("node:vm");
  const events: string[][] = [];
  let click: (event: unknown) => void = () => {
    throw Error("missing listener");
  };
  const board = {
    contains: () => true,
    addEventListener: (_: string, fn: typeof click) => {
      click = fn;
    },
  };
  const win = {
    appHealth: { track: (...args: string[]) => events.push(args) },
    addEventListener() {},
  };
  const doc = {
    getElementById: (id: string) => (id === "boardBody" ? board : null),
    addEventListener() {},
  };
  runInNewContext(browserLogger, {
    window: win,
    document: doc,
    location: { pathname: "/leaderboard" },
  });
  const target = {
    closest: (selector: string) => (selector.includes("gallery=") ? {} : null),
  };
  click({ target, defaultPrevented: true });
  click({ target: { closest: () => null } });
  expect(events).toHaveLength(0);
  for (let i = 0; i < 10; i++) click({ target, button: 0 });
  expect(events).toEqual([["leaderboard_try_clicked"]]);
  const playground = await readFile(
    new URL("../pages/playground.astro", import.meta.url),
    "utf8",
  );
  expect(playground).toContain("<Default {...layoutProps} telemetry={false}>");
});
