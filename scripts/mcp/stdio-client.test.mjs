import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { once } from "node:events";
import {
  mkdtempSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
import { createInterface } from "node:readline";
import test from "node:test";
import { fileURLToPath } from "node:url";

const SERVER = fileURLToPath(new URL("./server.py", import.meta.url));
const SMOKE = fileURLToPath(new URL("./smoke.py", import.meta.url));
const REPO = path.resolve(path.dirname(SERVER), "../..");
const SAE_TOOL = "summarize_sae_timeline";

function assertSaeDiscovery(listing) {
  const listed = listing.result.tools.find(
    (tool) => tool.name === "analyze_traces",
  );
  assert.ok(listed.inputSchema.properties.sae);
  assert.equal(listed.annotations.readOnlyHint, true);
  assert.equal(listed.annotations.openWorldHint, false);
}

test("SAE tool reads ordered checkpoint metrics and omits artifact locations", () => {
  const metric = (step, mse, group) => ({
    step,
    mse,
    ...group,
    d_model: 128,
    d_features: 256,
    l0_per_sample: 32,
    l0_frac: 0.125,
    sae_path: "/private/SAE-MARKER.safetensors",
    ckpt_path: "/private/CHECKPOINT-MARKER.bin",
    note: "PRIVATE-METRIC-MARKER",
  });
  const jsonl = [
    JSON.stringify(metric(12, 0.25, { layers: [2, 10] })),
    JSON.stringify(metric(7, 0.5, { layer: 10 })),
    JSON.stringify(metric(5, 0, { layers: [2, 10] })),
    "invalid json",
    JSON.stringify(metric(12, 0.125, { layers: [2, 10] })),
  ].join("\n");
  const args = [
    { jsonl },
    { jsonl, layer_group: "2,10", limit: 2 },
    { jsonl, layer_group: "2,10", offset: 2 },
    { jsonl, layer_group: "10" },
    { jsonl, layer_group: "99" },
    { jsonl, path: "/tmp/private.jsonl" },
    { jsonl: "é".repeat(128001) },
  ];
  const messages = [
    {
      jsonrpc: "2.0",
      id: 1,
      method: "initialize",
      params: {
        protocolVersion: "2025-11-25",
        capabilities: {},
        clientInfo: { name: "sae-fixture", version: "1" },
      },
    },
    { jsonrpc: "2.0", id: 2, method: "tools/list" },
    ...args.map((arguments_, index) => ({
      jsonrpc: "2.0",
      id: index + 3,
      method: "tools/call",
      params: { name: SAE_TOOL, arguments: arguments_ },
    })),
  ];
  const child = spawnSync("python3", [SERVER], {
    cwd: REPO,
    encoding: "utf8",
    input: messages.map((message) => JSON.stringify(message)).join("\n") + "\n",
    timeout: 5000,
  });
  assert.equal(child.status, 0, child.stderr);
  assert.equal(child.stderr, "");
  assert.doesNotMatch(
    child.stdout,
    /SAE-MARKER|CHECKPOINT-MARKER|PRIVATE-METRIC-MARKER/,
  );
  const [, listing, all, first, second, legacy, ...invalid] = child.stdout
    .trim()
    .split("\n")
    .map(JSON.parse);
  assertSaeDiscovery(listing);
  assert.equal(all.result.structuredContent.selected_group, null);
  assert.deepEqual(
    all.result.structuredContent.rows.map(({ step, mse }) => [step, mse]),
    [
      [5, 0],
      [7, 0.5],
      [12, 0.25],
      [12, 0.125],
    ],
  );
  const timeline = first.result.structuredContent;
  assert.equal(timeline.row_count, 4);
  assert.equal(timeline.skipped_rows, 1);
  assert.deepEqual(timeline.groups, [
    { id: "2,10", row_count: 3, first_step: 5, last_step: 12 },
    { id: "10", row_count: 1, first_step: 7, last_step: 7 },
  ]);
  assert.equal(timeline.selected_group, "2,10");
  assert.deepEqual(
    timeline.rows.map(({ step, mse }) => [step, mse]),
    [
      [5, 0],
      [12, 0.25],
    ],
  );
  assert.equal(timeline.latest.mse, 0.125);
  assert.equal(timeline.next_offset, 2);
  assert.deepEqual(second.result.structuredContent.rows, [timeline.latest]);
  assert.equal(second.result.structuredContent.next_offset, null);
  assert.deepEqual(legacy.result.structuredContent.latest.layers, [10]);
  assert.equal(legacy.result.structuredContent.latest.l0_per_sample, 32);
  for (const response of invalid) assert.equal(response.result.isError, true);
});

test("client-style stdio config launches the local server and reads synthetic run status", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "posttrainllm-mcp-client-"));
  try {
    const fixtureServer = path.join(root, "scripts", "mcp", "server.py");
    mkdirSync(path.dirname(fixtureServer), { recursive: true });
    writeFileSync(fixtureServer, readFileSync(SERVER));
    writeFileSync(
      path.join(path.dirname(fixtureServer), "checkpoint_header.py"),
      readFileSync(new URL("./checkpoint_header.py", import.meta.url)),
    );
    const runs = path.join(root, "runs", "synthetic-client-run");
    mkdirSync(runs, { recursive: true });
    writeFileSync(
      path.join(runs, "run-status.json"),
      JSON.stringify({
        schema_version: 1,
        run_id: "synthetic-client-run",
        revision: 3,
        phase: "evaluating",
        updated_at: "2099-01-01T00:00:00Z",
        failure: null,
        imported: false,
      }),
    );

    const configPath = path.join(root, "client-config.json");
    writeFileSync(
      configPath,
      JSON.stringify({
        mcpServers: {
          posttrainllm: {
            command: "python3",
            args: [fixtureServer, "--local-factory-status"],
          },
        },
      }),
    );
    const config = JSON.parse(readFileSync(configPath, "utf8"));
    const server = config.mcpServers.posttrainllm;
    const metadata = {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientCapabilities": {},
      "io.modelcontextprotocol/clientInfo": {
        name: "synthetic-client",
        version: "1",
      },
    };
    const requests = [
      { jsonrpc: "2.0", id: 1, method: "server/discover", _meta: metadata },
      { jsonrpc: "2.0", id: 2, method: "tools/list", _meta: metadata },
      {
        jsonrpc: "2.0",
        id: 3,
        method: "tools/call",
        _meta: metadata,
        params: {
          name: "read_factory",
          arguments: { run: { run_id: "synthetic-client-run" } },
        },
      },
    ];
    const child = spawnSync(server.command, server.args, {
      cwd: root,
      env: { PATH: process.env.PATH, PYTHONIOENCODING: "utf-8" },
      encoding: "utf8",
      input:
        requests.map((request) => JSON.stringify(request)).join("\n") + "\n",
      timeout: 5000,
    });
    assert.equal(child.status, 0, child.stderr);
    assert.equal(child.stderr, "");

    const responses = child.stdout
      .trim()
      .split("\n")
      .map((line) => JSON.parse(line));
    assert.deepEqual(
      responses.map((response) => response.id),
      [1, 2, 3],
    );
    assert.deepEqual(responses[0].result.protocolVersions, ["2026-07-28"]);
    const tools = new Set(responses[1].result.tools.map((tool) => tool.name));
    assert.ok(tools.has("read_factory"));
    assert.ok(!tools.has("get_factory_run"));
    assert.deepEqual(responses[2].result.structuredContent.run, {
      run_id: "synthetic-client-run",
      revision: 3,
      phase: "evaluating",
      updated_at: "2099-01-01T00:00:00Z",
      stale: false,
      imported: false,
    });
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("Python MCP smoke covers catalog, private-data, and factory-run edge cases", () => {
  const child = spawnSync("python3", [SMOKE], {
    cwd: REPO,
    env: { PATH: process.env.PATH, PYTHONIOENCODING: "utf-8" },
    encoding: "utf8",
    timeout: 30000,
  });
  assert.equal(child.status, 0, child.stderr);
  assert.equal(child.stderr, "");
  assert.match(child.stdout, /MCP stdio smoke passed/);
});

test(
  "stdio client receives only bounded training log summary",
  { timeout: 10_000 },
  async (t) => {
    const child = spawn("python3", [SERVER], {
      cwd: REPO,
      stdio: ["pipe", "pipe", "pipe"],
    });
    const reader = createInterface({ input: child.stdout });
    const pending = new Map();
    let requestId = 0;
    let stderr = "";
    child.stderr.setEncoding("utf8").on("data", (chunk) => {
      stderr += chunk;
    });
    reader.on("line", (line) => {
      const response = JSON.parse(line);
      const resolveResponse = pending.get(response.id);
      if (resolveResponse) {
        pending.delete(response.id);
        resolveResponse(response);
      }
    });
    t.after(async () => {
      if (child.exitCode === null) {
        child.kill();
        await once(child, "exit");
      }
    });

    const meta = {
      "io.modelcontextprotocol/protocolVersion": "2026-07-28",
      "io.modelcontextprotocol/clientCapabilities": {},
      "io.modelcontextprotocol/clientInfo": {
        name: "synthetic-smoke",
        version: "1",
      },
    };
    const request = (method, params) => {
      const id = ++requestId;
      return new Promise((resolveResponse, reject) => {
        const timeout = setTimeout(() => {
          pending.delete(id);
          reject(new Error("MCP stdio request timed out"));
        }, 3000);
        pending.set(id, (response) => {
          clearTimeout(timeout);
          resolveResponse(response);
        });
        child.stdin.write(
          `${JSON.stringify({ jsonrpc: "2.0", id, method, params, _meta: meta })}\n`,
        );
      });
    };

    const listed = await request("tools/list", {});
    const tool = listed.result.tools.find(
      (entry) => entry.name === "analyze_traces",
    );
    assert.equal(tool.annotations.readOnlyHint, true);
    assert.equal(tool.inputSchema.additionalProperties, false);

    const payload = [
      { type: "meta", preset: "PRIVATE-PRESET-MARKER" },
      {
        type: "step",
        step: 8,
        loss: 0.75,
        lr: 0.001,
        step_per_s: 2.5,
        spike: true,
        private_text: "PRIVATE-LOG-MARKER",
      },
      { type: "val", step: 8, val_loss: 0.8 },
      { type: "done", step: 8 },
    ]
      .map((entry) => JSON.stringify(entry))
      .join("\n");
    const response = await request("tools/call", {
      name: "analyze_traces",
      arguments: { training: { jsonl: payload } },
    });
    const summary = response.result.structuredContent.summary;
    assert.equal(summary.status, "completed");
    assert.deepEqual(summary.loss_series, [{ step: 8, value: 0.75 }]);
    assert.deepEqual(summary.learning_rate_series, [{ step: 8, value: 0.001 }]);
    assert.deepEqual(summary.validation_loss_series, [{ step: 8, value: 0.8 }]);
    assert.deepEqual(summary.step_rate_series, [{ step: 8, value: 2.5 }]);
    assert.deepEqual(summary.spike_steps, [8]);
    assert.doesNotMatch(
      JSON.stringify(response),
      /PRIVATE-(?:PRESET|LOG)-MARKER/,
    );

    const pathAttempt = await request("tools/call", {
      name: "summarize_training_log",
      arguments: { jsonl: payload, path: "/private/owner-run.jsonl" },
    });
    assert.equal(pathAttempt.result.isError, true);
    assert.equal(pathAttempt.result.content[0].text, "Invalid tool arguments.");
    assert.equal(stderr, "");
  },
);

test("Serve counters are opt-in and only read the configured local runtime", async (t) => {
  const { createServer } = await import("node:http");
  const name = "get_local_serve_status";
  let requests = 0;
  const status = {
    service: "posttrainllm.serve.v1",
    ready: true,
    openai: 3,
    ollama: 1,
  };
  const server = createServer((req, res) => {
    assert.equal(req.url, "/v1/posttrainllm/status");
    assert.equal(req.method, "GET");
    assert.equal(req.headers["x-posttrainllm-status"], "1");
    const replies = [
      status,
      { ...status, service: "other" },
      { ...status, openai: false },
      { ...status, path: "PRIVATE" },
    ];
    const value = replies[requests++];
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify(value));
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => server.close());
  const args = ["--local-serve-port", String(server.address().port)];
  async function run(options, input = {}) {
    const child = spawn("python3", [SERVER, ...options], {
      stdio: ["pipe", "pipe", "inherit"],
      timeout: 8000,
    });
    const lines = createInterface({ input: child.stdout });
    const messages = [
      {
        method: "initialize",
        params: {
          protocolVersion: "2025-11-25",
          capabilities: {},
          clientInfo: { name: "fixture", version: "1" },
        },
      },
      { method: "tools/list", params: {} },
      { method: "tools/call", params: { name, arguments: input } },
    ];
    child.stdin.end(
      messages
        .map((m, i) => JSON.stringify({ jsonrpc: "2.0", id: i + 1, ...m }))
        .join("\n") + "\n",
    );
    const output = [];
    for await (const line of lines) output.push(JSON.parse(line).result);
    assert.equal(
      output[1].tools.some((tool) => tool.name === name),
      options.length > 0,
    );
    assert.doesNotMatch(JSON.stringify(output[2]), /PRIVATE/);
    return output[2];
  }
  assert.equal((await run([])).isError, true);
  assert.equal((await run(args, { port: 80 })).isError, true);
  assert.equal(requests, 0);
  assert.deepEqual(JSON.parse((await run(args)).content[0].text), status);
  for (let i = 0; i < 3; i++) assert.equal((await run(args)).isError, true);
  assert.equal(requests, 4);
  server.close();
  await once(server, "close");
  assert.equal((await run(args)).isError, true);
});
