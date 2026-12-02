import { readFile, writeFile } from "node:fs/promises";
import { parseArgs } from "node:util";
import { artifacts } from "../../browser/src/artifacts.ts";

const { values } = parseArgs({ options: { check: { type: "boolean" } } });
const registry = new URL("./public-artifacts.json", import.meta.url);
const json = JSON.stringify({ schema_version: 1, artifacts }, null, 2) + "\n";

if (values.check) {
  if ((await readFile(registry, "utf8")) !== json) {
    throw new Error(
      "Public artifact registry differs from the website. Run node scripts/mcp/generate-public-artifacts.mjs.",
    );
  }
} else {
  await writeFile(registry, json);
}
