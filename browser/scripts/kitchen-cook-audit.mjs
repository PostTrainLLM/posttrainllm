import { mkdir } from "node:fs/promises";
await mkdir(
  process.env.KITCHEN_EVIDENCE_DIR || "../artifacts/design/llm-kitchen",
  { recursive: true },
);
// Real verification uses ONE optimizer step; UI/lifecycle uses a controlled worker.
import assertEqual from "node:assert/strict";
import { chromium } from "playwright";
import { writeFile, readFile } from "node:fs/promises";
const origin = new URL(process.env.KITCHEN_URL || "http://127.0.0.1:4173")
  .origin;
const local = ["127.0.0.1", "localhost", "[::1]"].includes(
  new URL(origin).hostname,
);
const live = process.env.LIVE_COOK === "1";
const browser = await chromium.launch({
  headless: true,
  args: ["--disable-webgpu"],
});
const report = {
  mode: live
    ? "real WASM: one training step, same-weight generation/export"
    : "controlled worker: UI and lifecycle",
  results: [],
  errors: [],
};
const assert = (value, message) => {
  if (!value) throw new Error(message);
};
try {
  for (const width of live ? [390, 768, 1440] : [1366, 390]) {
    const context = await browser.newContext({
      serviceWorkers: "block",
      viewport: {
        width,
        height:
          width === 390
            ? 844
            : width === 768
              ? 1024
              : width === 1440
                ? 900
                : 768,
      },
      reducedMotion: "reduce",
    });
    // Only the loopback fixture can exercise the participant path. No
    // production origin receives this override or any synthetic outcomes.
    if (local) {
      await context.route("**/*", (route) =>
        new URL(route.request().url()).origin === origin
          ? route.continue()
          : route.abort(),
      );
      await context.addInitScript((expectedOrigin) => {
        if (location.origin === expectedOrigin && window === window.top) {
          Object.defineProperty(navigator, "webdriver", { value: false });
        }
      }, origin);
    }
    // Observe the tracker API without counting these fixtures as visitor activity.
    await context.route("https://ingest.sassmaker.com/**", (route) =>
      route.abort(),
    );
    await context.route("https://health.sassmaker.com/tracker.js", (route) =>
      route.fulfill({
        contentType: "application/javascript",
        body: "window.kitchenEvents = []; window.appHealth = { track: (...args) => window.kitchenEvents.push(args) };",
      }),
    );
    await context.addInitScript(
      ({ live }) => {
        const Real = window.Worker;
        window.__cookingMessages = [];
        window.Worker = class {
          constructor(url, options) {
            if (live) {
              const worker = new Real(url, options);
              const post = worker.postMessage.bind(worker);
              worker.postMessage = (m, ...args) => {
                window.__cookingMessages.push(m.type);
                if (m.type === "train") m.config.maxSteps = 1;
                post(m, ...args);
              };
              return worker;
            }
            this.stopped = false;
          }
          postMessage(m) {
            window.__cookingMessages.push(m.type);
            const snapshot = (step) => {
              const state = new ArrayBuffer(8);
              new DataView(state).setInt32(0, step, true);
              return state;
            };
            const emit = (data) => {
              if (!this.stopped) this.onmessage?.({ data });
            };
            if (m.type === "train" || m.type === "continue") {
              emit({
                type: "progress",
                progress: {
                  step: 0,
                  maxSteps: 256,
                  trainLoss: 5.6,
                  tokensPerSecond: 0,
                },
              });
              this.pending = setTimeout(() => {
                emit({
                  type: "progress",
                  progress: {
                    step: 256,
                    maxSteps: 256,
                    trainLoss: 2.4,
                    tokensPerSecond: 1800,
                  },
                });
                emit({
                  type: "checkpoint",
                  state: snapshot(256),
                });
                emit({ type: "done", reason: "finished" });
              }, 150);
            }
            if (m.type === "stop") {
              clearTimeout(this.pending);
              emit({
                type: "checkpoint",
                state: snapshot(window.__cookStopStep ?? 8),
              });
              emit({ type: "done", reason: "stopped" });
            }
            if (m.type === "sample" && window.__cookErrorNext) {
              window.__cookErrorNext = false;
              emit({ type: "error", message: "Controlled inference failure" });
              return;
            }
            if (m.type === "sample")
              this.pending = setTimeout(
                () =>
                  emit({
                    type: "sample_done",
                    text: "Controlled completion, not model evidence.",
                  }),
                120,
              );
            if (m.type === "restore")
              setTimeout(() => emit({ type: "restored" }), 20);
          }
          terminate() {
            this.stopped = true;
            clearTimeout(this.pending);
          }
        };
      },
      { live },
    );
    const page = await context.newPage();
    page.on("pageerror", (e) => report.errors.push(e.message));
    await page.goto(`${origin}/articles/how-to-cook-an-llm`);
    const trackedEvents = () => page.evaluate(() => window.kitchenEvents);
    assertEqual.deepEqual(await trackedEvents(), []);
    assertEqual.equal(
      await page.locator('script[src="/app-health-log.js"]').count(),
      0,
    );
    await page.locator("[data-opening-source=explanation]").check();
    await page.locator(".start-journey").click();
    await page.locator("#chop-preview").click();
    await page.locator("#scene-forward").click();
    await page.locator("#prepare-batch").click();
    const batch = await page.locator("#prepared-text").textContent();
    await page.locator("#scene-forward").click();
    assert(
      await page.locator("#cook-step").isEnabled(),
      "Prepared batch cannot cook",
    );
    if (!live) {
      await page.evaluate(() => {
        window.__cookStopStep = 0;
      });
      await page.locator("#cook-step").click();
      await page.locator("#stop-cook").click();
      await page.waitForFunction(
        () => document.querySelector("#download-cooked").disabled === false,
      );
      const emptyDownload = page.waitForEvent("download");
      await page.evaluate(() =>
        document.querySelector("#download-cooked").click(),
      );
      await emptyDownload;
      assertEqual.deepEqual(await trackedEvents(), []);
      await page.evaluate(() => {
        delete window.__cookStopStep;
      });
    }
    const shortcut = page.locator("#try-cooked");
    assert(await shortcut.isHidden(), "Untrained weights offered a trial");
    const start = Date.now();
    await page.locator("#cook-step").press("Enter");
    await page.waitForFunction(
      () => document.querySelector("#send-chat").disabled === false,
      { timeout: 15000 },
    );
    assert(
      (await page.locator("#cook-loss").textContent()) !== "—",
      "No actual progress",
    );
    assertEqual.deepEqual(
      await trackedEvents(),
      local ? [["cook_completed"]] : [],
    );
    const stoveNav = await page.locator("#scene-controls").boundingBox();
    await page.screenshot({
      path: `${process.env.KITCHEN_EVIDENCE_DIR || "../artifacts/design/llm-kitchen"}/stove-ready-${width}.png`,
    });
    assert(
      stoveNav.y + stoveNav.height <= page.viewportSize().height,
      "Cooked stove navigation below viewport",
    );
    if (!live) {
      const before = await page.evaluate(() => window.__cookingMessages);
      assertEqual.equal(
        await page.evaluate(() => document.activeElement.id),
        "try-cooked",
      );
      await page.keyboard.press("Enter");
      const prompt = page.locator("#chat-prompt");
      assertEqual.equal(
        await prompt.inputValue(),
        batch.split(/\s+/).slice(0, 3).join(" "),
      );
      await prompt.fill("My own prompt");
      await page.goBack();
      await page.waitForURL("**#base-recipe");
      await shortcut.click();
      assertEqual.equal(await prompt.inputValue(), "My own prompt");
      assertEqual.deepEqual(
        await page.evaluate(() => window.__cookingMessages),
        before,
      );
      assertEqual.deepEqual(
        await trackedEvents(),
        local ? [["cook_completed"]] : [],
      );
      await page.locator('[data-journey-link][href="#base-recipe"]').click();
      await page.locator("#reset-cook").click();
      await page.locator("#stop-cook").click();
      await page.waitForFunction(
        () => document.querySelector("#send-chat").disabled === false,
      );
    }
    await page.locator("#scene-forward").click();
    await page.locator("[data-checkpoint=sft]").click();
    await page.locator("#scene-forward").click();
    await page.locator("[data-taste=b]").click();
    await page.locator("#simulate-feedback").click();
    await page.locator("#scene-forward").click();
    await page.locator("#add-garnish").click();
    await page.locator("#scene-forward").click();
    assert(
      await page.locator("#send-chat").isEnabled(),
      "Lost cooked model along journey",
    );
    await page.locator("#try-dinner").click();
    const prompt = await page.locator("#chat-prompt").inputValue();
    assert(
      batch.startsWith(prompt),
      "Suggested prompt unrelated to cooked corpus",
    );
    await page.locator("#send-chat").click();
    await page.waitForFunction(
      () =>
        document
          .querySelector("#chat-status")
          .textContent.includes("Actual output"),
      { timeout: 10000 },
    );
    const messages = await page.evaluate(() => window.__cookingMessages);
    const completion = await page.locator("#chat-log").textContent();
    const downloadPromise = page.waitForEvent("download");
    await page.locator("#download-cooked").click();
    const download = await downloadPromise;
    const bytes = await readFile(await download.path());
    assert(bytes.subarray(0, 4).toString() === "TGPT", "Not trainer file");
    const header = JSON.parse(
      bytes.subarray(12, 12 + bytes.readUInt32LE(8)).toString(),
    );
    assert(header.corpus.includes(batch), "Export lost training corpus");
    if (live)
      await download.saveAs(
        `${process.env.KITCHEN_EVIDENCE_DIR || "../artifacts/design/llm-kitchen"}/one-step-kitchen.tinygpt`,
      );
    const expectedEvents = [
      ["cook_completed"],
      ["table_generated"],
      ["kitchen_completed"],
      ["checkpoint_exported"],
    ];
    assertEqual.deepEqual(await trackedEvents(), local ? expectedEvents : []);
    const controls = await page.locator("#send-chat").boundingBox();
    const nav = await page.locator("#scene-controls").boundingBox();
    console.log({ width, controls, nav });
    await page.screenshot({
      path: `${process.env.KITCHEN_EVIDENCE_DIR || "../artifacts/design/llm-kitchen"}/cooked-${width}.png`,
    });
    assert(
      controls.y + controls.height <= page.viewportSize().height,
      "Final generation below viewport",
    );
    assert(
      nav.y + nav.height <= page.viewportSize().height,
      "Final navigation below viewport",
    );
    await page.screenshot({
      path: `${process.env.KITCHEN_EVIDENCE_DIR || "../artifacts/design/llm-kitchen"}/cooked-${width}.png`,
    });
    await page.locator("#scene-back").click();
    await page.locator('[data-journey-link][href="#ingredients"]').click();
    await page.locator("[data-ingredient][value=weather]").check();
    await page.locator('[data-journey-link][href="#chat"]').click();
    assert(
      (await page.locator("#chat-status").textContent()).includes(
        "previous batch",
      ),
      "Model misrepresented after ingredient change",
    );
    if (!live) {
      await page.locator("#send-chat").click();
      await page.locator("#stop-chat").click();
      await page.waitForFunction(
        () => document.querySelector("#send-chat").disabled === false,
      );
      assert(
        await page.locator("#download-cooked").isEnabled(),
        "Stop lost trained checkpoint",
      );
    }
    if (!live) {
      await page.evaluate(() => {
        window.__cookErrorNext = true;
      });
      await page.locator("#send-chat").click();
      await page.waitForFunction(() =>
        document
          .querySelector("#chat-status")
          .textContent.includes("checkpoint is safe"),
      );
      assert(
        await page.locator("#download-cooked").isEnabled(),
        "Runtime failure lost checkpoint",
      );
      assert(
        await page.locator("#chat-form").isHidden(),
        "Failed runtime retained a dead composer",
      );
    }
    assertEqual.deepEqual(await trackedEvents(), local ? expectedEvents : []);
    await page.reload();
    assertEqual.deepEqual(await trackedEvents(), []);
    assert(
      await page.locator("#send-chat").isDisabled(),
      "Reload silently restored invented model",
    );
    report.results.push({
      width,
      trainingMs: Date.now() - start,
      prompt,
      completion,
      checkpointBytes: bytes.length,
      viewport: true,
      messages,
    });
    await context.close();
  }
  assert(!report.errors.length, report.errors.join("\n"));
} finally {
  await browser.close();
  await writeFile(
    `${process.env.KITCHEN_EVIDENCE_DIR || "../artifacts/design/llm-kitchen"}/cook-${live ? "real" : "ui"}.json`,
    JSON.stringify(report, null, 2),
  );
}
console.log(JSON.stringify(report, null, 2));
