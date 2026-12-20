import { statSync } from "node:fs";
import { describe, expect, it } from "vitest";
import gallery from "../../public/gallery/manifest.json";
import { browserPlayable } from "../gallery-schema";

describe("published gallery", () => {
  it("keeps the Mac benchmark visible without advertising a download", () => {
    const flagship = gallery.models.find(
      (model) => model.id === "flagship-huge",
    )!;
    expect(flagship.benchmarks["fineweb-ppl-bpe"]).toBe(110.392);
    expect(browserPlayable(flagship)).toBe(false);
  });

  it("ships every playable local checkpoint", () => {
    const playable = gallery.models.filter(browserPlayable);
    expect(playable.map((model) => model.id)).toContain("tinystories");
    for (const model of playable) {
      if ("url" in model && model.url) continue;
      const file = new URL(
        "../../public/gallery/" + model.file,
        import.meta.url,
      );
      expect(statSync(file).size).toBeGreaterThan(0);
    }
  });
});
