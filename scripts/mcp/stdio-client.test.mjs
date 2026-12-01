import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  mkdtempSync,
  mkdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import os from "node:os";
import path from "node:path";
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
