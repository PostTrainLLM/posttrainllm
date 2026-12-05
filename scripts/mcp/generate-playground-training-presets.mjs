import { readFile, writeFile } from "node:fs/promises";
import { parseArgs } from "node:util";
import { HF_CATALOG } from "../../browser/src/datasets.ts";
import { PLAYGROUND_SHARE_FIELDS } from "../../browser/src/playground-share.ts";
import { ESTIMATE_CONSTANTS } from "../../browser/src/sizing-estimate.ts";
import {
  PRESETS,
  estimateParams,
  estimateTrainSeconds,
  headsFor,
} from "../../browser/src/sizing.ts";

const { values } = parseArgs({ options: { check: { type: "boolean" } } });
const registry = new URL("./playground-training-presets.json", import.meta.url);
const cpuProbeMs = 10; // Reference laptop in the sizing module's calibration.
const presets = PRESETS.map((preset) => ({
  id: preset.id,
  label: preset.label,
  layers: preset.layers,
  model_width: preset.dModel,
  context_length: preset.ctx,
  batch_size: preset.batch,
  max_steps: preset.maxSteps,
  attention_heads: headsFor(preset.dModel),
  estimated_parameters: estimateParams(
    preset.layers,
    preset.dModel,
    preset.ctx,
  ),
  recommended_backend: preset.recommendedBackend,
  requires_memory64: preset.requiresMemory64 ?? false,
  wasm_reference_seconds:
    preset.recommendedBackend === "wasm"
      ? estimateTrainSeconds(
          preset.layers,
          preset.dModel,
          preset.ctx,
          preset.batch,
          preset.maxSteps,
          cpuProbeMs,
        )
      : null,
  note: preset.note,
}));
const form = await readFile(
  new URL("../../browser/src/content/public/playground.html", import.meta.url),
  "utf8",
);
const modelWidthSelect = form.match(/<select id="dModel">([\s\S]*?)<\/select>/);
if (!modelWidthSelect)
  throw new Error("Missing Playground model width picker.");
const formWidths = Array.from(
  modelWidthSelect[1].matchAll(/<option value="(\d+)"/g),
  ([, width]) => Number(width),
);
if (!formWidths.length)
  throw new Error("Missing Playground model width options.");
const modelWidths = new Set([
  ...formWidths,
  ...PRESETS.map(({ dModel }) => dModel),
]);
const customEstimate = {
  byte_vocabulary: ESTIMATE_CONSTANTS.byteVocabulary,
  parameters_per_layer_width_squared:
    ESTIMATE_CONSTANTS.parametersPerLayerWidthSquared,
  wasm_calibration: ESTIMATE_CONSTANTS.wasmCalibration,
  attention_heads_by_width: Object.fromEntries(
    [...modelWidths].map((width) => [width, headsFor(width)]),
  ),
};
const json =
  JSON.stringify(
    {
      schema_version: 1,
      cpu_probe_ms: cpuProbeMs,
      presets,
      custom_estimate: customEstimate,
      share: {
        query_fields: PLAYGROUND_SHARE_FIELDS,
        curated_dataset_ids: HF_CATALOG.map(({ id }) => id),
      },
    },
    null,
    2,
  ) + "\n";

if (values.check) {
  if ((await readFile(registry, "utf8")) !== json) {
    throw new Error(
      "Training presets differ from the Playground. Run node scripts/mcp/generate-playground-training-presets.mjs.",
    );
  }
} else {
  await writeFile(registry, json);
}
