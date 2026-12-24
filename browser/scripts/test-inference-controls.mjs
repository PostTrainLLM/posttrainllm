/** Exercise the built inference controls in Chromium with a deterministic, local runtime fixture. */
import assert from "node:assert/strict";
import test from "node:test";
import { readFile } from "node:fs/promises";
import { extname, resolve } from "node:path";
import { chromium } from "playwright";

const liveOrigin = process.env.INFERENCE_TEST_ORIGIN;
const origin = liveOrigin ?? "http://localhost:43791";
const CDN = "https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.7.5";
const dist = resolve(import.meta.dirname, "../dist");
const runtime = `
window.fixture ??= { loads: [], runs: [], disposed: [] };
let initialProxy;
let initializationFailed = false;

export const env = { backends: { onnx: { wasm: {} } } };
export class TextStreamer {
  constructor(tokenizer, options) { this.options = options; }
}
export class InterruptableStoppingCriteria {
  constructor() { this.interrupted = false; }
  interrupt() { this.interrupted = true; }
}
export async function pipeline(task, id, options) {
  initialProxy ??= env.backends.onnx.wasm.proxy;
  if (initialProxy !== env.backends.onnx.wasm.proxy) throw new Error("Proxy mode changed on initialized runtime");
  const load = { task, id, device: options.device, dtype: options.dtype, proxy: env.backends.onnx.wasm.proxy, progress: options.progress_callback };
  window.fixture.loads.push(load);
  options.progress_callback({ status: 'progress', loaded: 1, total: 2, file: 'model.onnx' });
  if (initializationFailed) throw new Error('cached WASM initialization failure');
  if (id === 'fixture/typo') throw new Error('Could not locate file');
  if (id === 'fixture/abort') {
    initializationFailed = true;
    const error = new WebAssembly.RuntimeError('Aborted(out of memory)');
    throw env.backends.onnx.wasm.proxy ? structuredClone(error) : error;
  }
  if (id === 'fixture/fail') {
    initializationFailed = true;
    throw new Error("Can't create a session. ERROR_CODE: 1, ERROR_MESSAGE: bad model");
  }
  await new Promise(resolve => { load.finish = resolve; });
  const generator = async (messages, options) => {
    const run = { id, messages, options };
    window.fixture.runs.push(run);
    options.streamer.options.token_callback_function?.([1n, 2n]);
    await new Promise(resolve => { run.finish = resolve; });
    // A pending step and decoded text can arrive after an interrupt request.
    options.streamer.options.token_callback_function?.([3n, 4n, 5n]);
    options.streamer.options.callback_function('one ');
    options.streamer.options.callback_function('two');
  };
  generator.tokenizer = {};
  generator.dispose = async () => { window.fixture.disposed.push(id); };
  return generator;
};`;

async function routePage(route) {
  const request = route.request();
  const url = new URL(request.url());
  if (request.url() === CDN) {
    return route.fulfill({
      body: runtime,
      contentType: "text/javascript",
      headers: {
        "Access-Control-Allow-Origin": "*",
        "Cross-Origin-Resource-Policy": "cross-origin",
      },
    });
  }
  if (
    request.method() !== "GET" ||
    url.origin !== origin ||
    url.pathname.startsWith("/scripts/posthog")
  ) {
    return route.abort();
  }
  if (liveOrigin) return route.continue();
  const path = url.pathname === "/inference" ? "/inference.html" : url.pathname;
  const file = resolve(dist, "." + path);
  if (!file.startsWith(dist + "/")) return route.abort();
  try {
    return route.fulfill({
      body: await readFile(file),
      contentType:
        {
          ".html": "text/html",
          ".js": "text/javascript",
          ".css": "text/css",
          ".woff2": "font/woff2",
        }[extname(file)] ?? "application/octet-stream",
    });
  } catch {
    return route.abort();
  }
}

async function finishLoad(page, index) {
  await page.waitForFunction((i) => window.fixture?.loads[i]?.finish, index);
  await page.evaluate((i) => window.fixture.loads[i].finish(), index);
  await page.waitForFunction(() => !document.querySelector("#load").disabled);
}

async function finishRun(page, index) {
  await page.evaluate((i) => window.fixture.runs[i].finish(), index);
  await page.waitForFunction(() => !document.querySelector("#gen").disabled);
}

async function lateProgress(page, index) {
  await page.evaluate(
    (i) =>
      window.fixture.loads[i].progress({
        status: "progress",
        loaded: 1,
        total: 1,
        file: "tokenizer.json",
      }),
    index,
  );
}

async function assertDisabled(page, ids) {
  for (const id of ids)
    assert.equal(await page.locator(`#${id}`).isDisabled(), true, id);
}

async function verifyCustomAndLoading(page) {
  await page.goto(origin + "/inference");
  await page.locator("#device").selectOption("wasm");
  assert.equal(await page.locator("#gen").isDisabled(), true);
  assert.equal(await page.locator("#stop").isDisabled(), true);
  for (const id of [
    "model",
    "customId",
    "prompt",
    "loadStatus",
    "genStatus",
    "out",
  ]) {
    const masked = page.locator(`#${id}`);
    assert.equal(await masked.getAttribute("data-clarity-mask"), "true");
    assert.match(await masked.getAttribute("class"), /ph-no-capture/);
  }
  await page.locator("#customWrap summary").click();
  await page.waitForFunction(
    () => document.querySelector("#model").value === "__custom__",
  );
  await page.locator("#load").click();
  assert.match(
    await page.locator("#loadStatus").textContent(),
    /Enter a Hugging Face model id/,
  );
  await page
    .locator("#model")
    .selectOption("onnx-community/Qwen2.5-0.5B-Instruct");
  await page.locator("#customWrap summary").click();
  await page.locator("#customId").fill("fixture/custom");
  assert.equal(await page.locator("#model").inputValue(), "__custom__");
  await page.locator("#load").click();
  await page.waitForFunction(() => window.fixture?.loads[0]?.finish);
  await assertDisabled(page, [
    "load",
    "gen",
    "stop",
    "model",
    "device",
    "customId",
  ]);
  assert.deepEqual(
    await page.evaluate(() => {
      const { task, id, device, dtype, proxy } = window.fixture.loads[0];
      return { task, id, device, dtype, proxy };
    }),
    {
      task: "text-generation",
      id: "fixture/custom",
      device: "wasm",
      dtype: "q4f16",
      proxy: true,
    },
  );
  await finishLoad(page, 0);
  assert.match(
    await page.locator("#loadStatus").textContent(),
    /Ready: fixture\/custom on WASM/,
  );
  await lateProgress(page, 0);
  assert.match(await page.locator("#loadStatus").textContent(), /Ready:/);
}

async function verifyGeneration(page) {
  await page.locator("#temp").fill("0");
  await page.locator("#maxtok").fill("16");
  await page.locator("#gen").click();
  await page.waitForFunction(() => window.fixture?.runs[0]?.finish);
  assert.deepEqual(
    await page.evaluate(() => {
      const { do_sample, max_new_tokens, temperature } =
        window.fixture.runs[0].options;
      return { do_sample, max_new_tokens, temperature };
    }),
    { do_sample: false, max_new_tokens: 16, temperature: undefined },
  );
  assert.match(await page.locator("#ttft").textContent(), /^TTFT \d+ ms$/);
  assert.equal(await page.locator("#tps").textContent(), "2 tokens");
  assert.equal(await page.locator("#out").textContent(), "");
  await assertDisabled(page, [
    "load",
    "gen",
    "model",
    "device",
    "customId",
    "prompt",
    "temp",
    "maxtok",
  ]);
  await finishRun(page, 0);
  assert.equal(await page.locator("#genStatus").textContent(), "Done.");
  assert.equal(await page.locator("#out").textContent(), "one two");
  assert.match(await page.locator("#tps").textContent(), /^5 tokens/);
  // Stop must retain the lock until the running promise settles, and never become Done.
  await page.locator("#gen").click();
  await page.waitForFunction(() => window.fixture?.runs[1]?.finish);
  await page.locator("#stop").click();
  assert.equal(
    await page.evaluate(
      () => window.fixture.runs[1].options.stopping_criteria.interrupted,
    ),
    true,
  );
  assert.equal(await page.locator("#genStatus").textContent(), "Stopping…");
  await assertDisabled(page, ["stop", "gen", "load", "model", "device"]);
  await finishRun(page, 1);
  assert.equal(await page.locator("#genStatus").textContent(), "Stopped.");
  assert.equal(await page.locator("#out").textContent(), "");
  assert.equal(await page.locator("#tps").textContent(), "2 tokens");
  await page.locator("#temp").fill("");
  await page.locator("#gen").click();
  assert.match(
    await page.locator("#genStatus").textContent(),
    /temperature between/,
  );
  await page.locator("#temp").fill("0");
  await page.locator("#maxtok").fill("2049");
  await page.locator("#gen").click();
  assert.match(
    await page.locator("#genStatus").textContent(),
    /whole number of new tokens/,
  );
  assert.equal(await page.evaluate(() => window.fixture.runs.length), 2);
}

async function verifyInvalidationAndFailures(page) {
  await page.locator("#device").selectOption("webgpu");
  assert.equal(await page.locator("#gen").isDisabled(), true);
  assert.equal(await page.locator("#out").textContent(), "");
  assert.match(
    await page.locator("#loadStatus").textContent(),
    /Selection changed/,
  );
  await page.locator("#device").selectOption("wasm");
  assert.equal(await page.locator("#gen").isDisabled(), true);
  await page.locator("#customId").fill("fixture/fail");
  await page.locator("#load").click();
  await page.waitForFunction(() => !document.querySelector("#load").disabled);
  const failure = await page.locator("#loadStatus").textContent();
  assert.match(failure, /Load failed: Can't create a session/);
  await lateProgress(page, 1);
  assert.equal(await page.locator("#loadStatus").textContent(), failure);
  assert.equal(await page.locator("#gen").isDisabled(), true);
  assert.deepEqual(await page.evaluate(() => window.fixture.disposed), [
    "fixture/custom",
  ]);
  await page.locator("#customId").fill("fixture/retry");
  await page.locator("#load").click();
  await page.waitForFunction(() => window.fixture?.loads[2]?.finish);
  const loading = await page.locator("#loadStatus").textContent();
  await lateProgress(page, 0);
  await lateProgress(page, 1);
  assert.equal(await page.locator("#loadStatus").textContent(), loading);
  await finishLoad(page, 2);
  assert.match(
    await page.locator("#loadStatus").textContent(),
    /Ready: fixture\/retry on WASM/,
  );
  await page
    .locator("#model")
    .selectOption("onnx-community/Qwen2.5-0.5B-Instruct");
  assert.equal(await page.locator("#gen").isDisabled(), true);
}

async function verifyDeviceSwitch(page) {
  await page.locator("#device").selectOption("webgpu");
  await page.locator("#load").click();
  await finishLoad(page, 3);
  assert.match(await page.locator("#loadStatus").textContent(), /on WEBGPU/);
  await page.locator("#device").selectOption("wasm");
  await page.locator("#load").click();
  await finishLoad(page, 4);
  const selected = await page.locator("#model").inputValue();
  await page.locator("#customWrap summary").click();
  await page.waitForFunction(() => document.querySelector("#customWrap").open);
  await page.evaluate(
    () =>
      new Promise((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(resolve)),
      ),
  );
  assert.equal(await page.locator("#model").inputValue(), selected);
  assert.equal(await page.locator("#gen").isDisabled(), false);
  assert.match(await page.locator("#loadStatus").textContent(), /on WASM/);
  assert.deepEqual(
    await page.evaluate(() =>
      window.fixture.loads
        .slice(3)
        .map(({ device, proxy }) => ({ device, proxy })),
    ),
    [
      { device: "webgpu", proxy: false },
      { device: "wasm", proxy: true },
    ],
  );
}

async function verifyBoundedRetries(page) {
  await page.locator("#useCustom").click();
  assert.equal(await page.locator("#model").inputValue(), "__custom__");
  for (let i = 0; i < 4; i++) {
    await page.locator("#customId").fill("fixture/typo");
    await page.locator("#load").click();
    await page.waitForFunction(() => !document.querySelector("#load").disabled);
    assert.match(
      await page.locator("#loadStatus").textContent(),
      /Could not locate file/,
    );
  }
  await page.locator("#customId").fill("fixture/valid");
  await page.locator("#load").click();
  await finishLoad(page, 9);
  await page.locator("#customId").fill("fixture/abort");
  await page.locator("#load").click();
  await page.waitForFunction(() => !document.querySelector("#load").disabled);
  assert.match(await page.locator("#loadStatus").textContent(), /Aborted/);
  await page.locator("#customId").fill("fixture/valid");
  await page.locator("#load").click();
  await finishLoad(page, 11);
  assert.match(await page.locator("#loadStatus").textContent(), /on WASM/);
  await page.locator("#customId").fill("fixture/fail");
  await page.locator("#load").click();
  await page.waitForFunction(() => !document.querySelector("#load").disabled);
  assert.match(
    await page.locator("#loadStatus").textContent(),
    /Reload this page/,
  );
  await page.locator("#customId").fill("fixture/valid");
  await page.locator("#device").selectOption("webgpu");
  await page.locator("#load").click();
  await finishLoad(page, 13);
  await page.locator("#customId").fill("fixture/abort");
  await page.locator("#load").click();
  await page.waitForFunction(() => !document.querySelector("#load").disabled);
  assert.match(await page.locator("#loadStatus").textContent(), /Aborted/);
  await page.locator("#customId").fill("fixture/valid");
  await page.locator("#load").click();
  await finishLoad(page, 15);
  assert.match(await page.locator("#loadStatus").textContent(), /on WEBGPU/);
}

await test("inference selection, generation, cancellation and late progress", async () => {
  const browser = await chromium.launch({
    channel: process.platform === "darwin" ? "chrome" : undefined,
  });
  try {
    const page = await browser.newPage({
      viewport: { width: 390, height: 844 },
      serviceWorkers: "block",
    });
    // Simulate availability only; actual hardware is never used by the fixture.
    await page.addInitScript(() => {
      if (!navigator.gpu)
        Object.defineProperty(navigator, "gpu", { value: {} });
    });
    await page.route("**/*", routePage);
    await verifyCustomAndLoading(page);
    await verifyGeneration(page);
    await verifyInvalidationAndFailures(page);
    await verifyDeviceSwitch(page);
    await verifyBoundedRetries(page);
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
      true,
    );
  } finally {
    await browser.close();
  }
});
