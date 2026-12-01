import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../..");

test("stdio client receives only bounded training log summary", async (t) => {
  const child = spawn("python3", ["scripts/mcp/server.py"], {
    cwd: root,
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
});
