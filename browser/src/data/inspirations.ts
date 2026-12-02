/**
 * Public acknowledgments. The study registry owns dispositions and local
 * evidence; this list groups writeups by product and adds primary links.
 */
import studyRegistry from "../../../docs/studies/registry.json";
import registry from "./inspiration-registry.json";

export interface Inspiration {
  slug: string;
  name: string;
  thread: string;
  opening: string;
  source: { label: string; href: string };
  studyIds: string[];
  localRead?: string;
  boundary?: string;
  evidence?: { label: string; href: string }[];
  reading?: { label: string; href: string }[];
}

export const inspirations: Inspiration[] = registry.entries;

const studiesById = new Map(
  studyRegistry.studies.map((study) => [study.id, study]),
);

export function inspirationStudies(entry: Inspiration) {
  return entry.studyIds.map((id) => {
    const study = studiesById.get(id);
    if (!study) throw new Error(`Unknown inspiration study: ${id}`);
    return study;
  });
}

export function validateInspirationCoverage(): string[] {
  const ids = inspirations.flatMap((entry) => entry.studyIds);
  const expected = studyRegistry.studies.map((study) => study.id);
  return [
    ...expected
      .filter((id) => !ids.includes(id))
      .map((id) => `Uncovered study: ${id}`),
    ...ids
      .filter((id, index) => ids.indexOf(id) !== index)
      .map((id) => `Duplicate study: ${id}`),
  ];
}
