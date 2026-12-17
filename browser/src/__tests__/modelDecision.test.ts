import { describe, expect, it } from "vitest";
import { artifacts, getArtifact } from "../artifacts";

describe("public model decisions", () => {
  it("gives each Hub model an exercise and a specific evidence destination", () => {
    const models = artifacts.filter((entry) => entry.modelRepoId);
    expect(models).toHaveLength(6);
    for (const entry of models) {
      if (entry.slug === "pace-intent-router-v8") continue;
      expect(entry.decision?.choices).toHaveLength(2);
      expect(entry.decision?.href).toMatch(/^\/docs\/[^#]+#[a-z0-9-]+$/);
      for (const [option, feedback] of entry.decision!.choices) {
        expect(option.trim()).not.toEqual("");
        expect(feedback.trim()).not.toEqual("");
      }
    }
  });

  it("uses the original precision and separates the later ReST suite", () => {
    const entry = getArtifact("qwen3-4b-multibackend-distilled")!;
    const [stock, specialist, candidate] = entry.tables[0].rows.map((row) =>
      Number.parseFloat(row[3]),
    );
    expect(candidate).toBe(30.8);
    expect(entry.metrics.find((m) => m.label === "Breadth delta")?.value).toBe(
      (candidate - stock).toFixed(1) + "pp",
    );
    expect(entry.blockers[0].why).toContain(
      (specialist - candidate).toFixed(1) + " points",
    );
    expect(
      entry.comparisons.find((c) => c.name.includes("ReST"))?.comparability,
    ).toBe("Directional");
  });
});
