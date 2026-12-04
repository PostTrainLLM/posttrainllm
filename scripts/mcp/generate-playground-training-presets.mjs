import { readFile, writeFile } from "node:fs/promises";
import { parseArgs } from "node:util";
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
const json =
  JSON.stringify(
    { schema_version: 1, cpu_probe_ms: cpuProbeMs, presets },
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
