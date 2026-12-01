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

test("client-style stdio config launches the local server and reads synthetic run status", () => {
  const root = mkdtempSync(path.join(os.tmpdir(), "posttrainllm-mcp-client-"));
  try {
    const fixtureServer = path.join(root, "scripts", "mcp", "server.py");
    mkdirSync(path.dirname(fixtureServer), { recursive: true });
    writeFileSync(fixtureServer, readFileSync(SERVER));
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
          name: "get_factory_run",
          arguments: { run_id: "synthetic-client-run" },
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
    assert.ok(tools.has("list_factory_runs"));
    assert.ok(tools.has("get_factory_run"));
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
      (entry) => entry.name === "summarize_training_log",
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
      name: "summarize_training_log",
      arguments: { jsonl: payload },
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
