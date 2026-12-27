import { trackKitchenEvent } from "../kitchen/kitchen-events";
import { describe, expect, it, vi } from "vitest";
import {
  cookingCorpus,
  kitchenConfig,
  kitchenModelFile,
} from "../kitchen/cook-model";
describe("actual cooking contract", () => {
  it("repeats only selected prepared text for the tiny overfit lesson", () => {
    expect(() => cookingCorpus(" ")).toThrow();
    const text = "café beans";
    const corpus = cookingCorpus(text);
    expect(new TextEncoder().encode(corpus).length).toBeGreaterThanOrEqual(
      2048,
    );
    expect(corpus.split("\n\n").every((part) => part === text)).toBe(true);
  });
  it("exports the existing trainer format with the exact weights and corpus", async () => {
    const state = new Uint8Array([3, 0, 0, 0, 17, 31]).buffer;
    const buf = await kitchenModelFile(
      kitchenConfig,
      state,
      "picked batch",
    ).arrayBuffer();
    const view = new DataView(buf);
    expect(new TextDecoder().decode(new Uint8Array(buf, 0, 4))).toBe("TGPT");
    expect(view.getUint32(4, true)).toBe(1);
    const length = view.getUint32(8, true);
    const header = JSON.parse(
      new TextDecoder().decode(new Uint8Array(buf, 12, length)),
    );
    expect(header.config).toEqual(kitchenConfig);
    expect(header.corpus).toBe("picked batch");
    expect(new Uint8Array(buf.slice(12 + length))).toEqual(
      new Uint8Array(state),
    );
  });
});

describe("kitchen completion actors", () => {
  it.each([
    [false, "", true],
    [false, "?utm_source=recipe", true],
    [true, "", false],
    [false, "?fleet_qa=1", false],
    [false, "?fleet_internal=1", false],
    [false, "?fleet_qa=0&fleet_qa=1", false],
  ] as const)("webdriver=%s search=%s", (webdriver, search, eligible) => {
    const track = vi.fn();
    vi.stubGlobal("window", {
      navigator: { webdriver },
      location: { search },
      appHealth: { track },
    });
    try {
      trackKitchenEvent("cook_completed");
      expect(track.mock.calls).toEqual(eligible ? [["cook_completed"]] : []);
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
