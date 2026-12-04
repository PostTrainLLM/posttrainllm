import { readFile, writeFile } from "node:fs/promises";
import { parseArgs } from "node:util";
import { learningUnits } from "../../browser/src/learning/content.ts";
import { inferenceSessions } from "../../browser/src/learning/inference-content.ts";

const { values } = parseArgs({ options: { check: { type: "boolean" } } });
const registry = new URL("./learning-sessions.json", import.meta.url);
const routes = [
  {
    id: "ground-up",
    source: "browser/src/learning/content.ts",
    sessions: learningUnits,
  },
  {
    id: "inference-systems-13w",
    source: "browser/src/learning/inference-content.ts",
    sessions: inferenceSessions.map(({ lesson, ...session }) => session),
  },
];
const json = JSON.stringify({ schema_version: 1, routes }, null, 2) + "\n";

if (values.check) {
  if ((await readFile(registry, "utf8")) !== json) {
    throw new Error(
      "Learning sessions differ from the browser. Run node scripts/mcp/generate-learning-sessions.mjs.",
    );
  }
} else {
  await writeFile(registry, json);
}
