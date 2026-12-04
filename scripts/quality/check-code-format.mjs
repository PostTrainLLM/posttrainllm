#!/usr/bin/env node

import { changedFiles, commandWithUvx, run } from "./code-health-files.mjs";
import { verifiedKernelSnapshots } from "./verified-kernel-snapshots.mjs";

if (process.env.CODE_HEALTH_SKIP_SWIFT !== "1") {
  run("swiftformat", ["--lint", "native-mac/Sources", "native-mac/Tests"]);
}

const snapshots = verifiedKernelSnapshots();
console.log(`Verified ${snapshots.size} immutable scored kernel snapshots.`);
const pythonFiles = changedFiles([".py"]).filter(
  (file) => !snapshots.has(file),
);
if (pythonFiles.length > 0) {
  const ruff = commandWithUvx("ruff", ["ruff==0.16.2"]);
  run(ruff.command, [...ruff.prefix, "format", "--check", ...pythonFiles]);
}

// Compiler outputs guarded byte-for-byte by a drift smoke. Reformatting them
// would make the two gates contradict each other: prettier demands its own
// style, the drift check demands exactly what the generator emits.
//
//   browser/public/report-cards/   fine-tune report-card drift smoke
//   evals/everyday-benchmark/      render_everyday_benchmark_report.py --check
//   browser/public/tinygpt*.js    pinned Emscripten wasm-drift job
//   scripts/mcp/public-artifacts.json  generate-public-artifacts.mjs --check
//   scripts/mcp/learning-sessions.json  generate-learning-sessions.mjs --check
const prettierFiles = changedFiles([
  ".js",
  ".mjs",
  ".cjs",
  ".ts",
  ".tsx",
  ".astro",
  ".json",
]).filter(
  (file) =>
    !file.startsWith("browser/public/report-cards/") &&
    !file.startsWith("evals/everyday-benchmark/") &&
    file !== "scripts/mcp/public-artifacts.json" &&
    file !== "scripts/mcp/learning-sessions.json" &&
    !["browser/public/tinygpt.js", "browser/public/tinygpt64.js"].includes(
      file,
    ),
);
if (prettierFiles.length > 0) {
  run("pnpm", [
    "exec",
    "prettier",
    "--plugin",
    "prettier-plugin-astro",
    "--check",
    ...prettierFiles,
  ]);
}

console.log(
  `Format: Swift ${process.env.CODE_HEALTH_SKIP_SWIFT === "1" ? "covered by the macOS lane" : "passed"}; ` +
    `${pythonFiles.length} changed Python and ${prettierFiles.length} changed web/config files passed.`,
);
