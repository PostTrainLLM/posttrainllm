/** Shared calibration inputs for the Playground and generated MCP registry. */
export const ESTIMATE_CONSTANTS = {
  byteVocabulary: 256,
  parametersPerLayerWidthSquared: 12,
  wasmCalibration: 1.7e10, // K · ms · params for the reference machine
} as const;
