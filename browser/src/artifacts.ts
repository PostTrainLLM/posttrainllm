export type ArtifactState =
  | "release-ready-metadata"
  | "release-ready-weights"
  | "candidate-current-best"
  | "report-ready-candidate"
  | "report-only"
  | "blocked"
  | "parked";

type ArtifactMetricEvidence =
  "measured" | "historical" | "derived" | "observed" | "not-measured";

type ArtifactMetric = {
  label: string;
  value: string;
  context: string;
  evidence: ArtifactMetricEvidence;
};

type ArtifactTable = {
  title: string;
  columns: string[];
  rows: string[][];
};

type ArtifactComparison = {
  name: string;
  metric: string;
  score: string;
  size: string;
  comparability: "Direct" | "Directional" | "Not comparable";
  note: string;
  sourceHref?: string;
};

/// Outcome labels emitted by the report-card compiler. Only the two ship
/// labels may appear on a `ship` decision, so a report-only or rejected
/// artifact can never read as shipped. Mirrors
/// `fine_tune_report_card.OUTCOME_LABELS`.
export type ReportCardOutcome =
  "shipped-specialist" | "routed-ship" | "report-only" | "rejected";

/// A published Fine-Tune Report Card for this artifact. Compiled offline from
/// recorded factory evidence by `scripts/factory/build_fine_tune_report_card.py` and
/// served as a static page from `browser/public/report-cards/`.
///
/// This is a *link plus label* only: the report card itself is the source of
/// truth for its numbers, and duplicating them here would let the two surfaces
/// drift. It does not change weight-release policy — `state` still governs
/// what may be released.
type ArtifactReportCard = {
  outcome: ReportCardOutcome;
  /// False whenever the ship decision cannot be traced end to end (historical
  /// values, unvalidated benchmark, unchecked leakage, open blockers).
  verified: boolean;
  href: string;
  jsonHref: string;
};

export type ArtifactEntry = {
  slug: string;
  title: string;
  eyebrow: string;
  state: ArtifactState;
  date: string;
  summary: string;
  lede: string;
  kind: string;
  modelRepoId?: string;
  decision?: {
    question: string;
    choices: [string, string][];
    label: string;
    href: string;
  };
  tags: string[];
  metrics: ArtifactMetric[];
  comparisons: ArtifactComparison[];
  tables: ArtifactTable[];
  evidence: { label: string; href: string }[];
  blockers: { blocker: string; why: string; unblock: string }[];
  nextAction: string;
  reportCard?: ArtifactReportCard;
};

export const stateLabel: Record<ArtifactState, string> = {
  "release-ready-metadata": "Release-ready metadata",
  "release-ready-weights": "Release-ready weights",
  "candidate-current-best": "Current-best candidate",
  "report-ready-candidate": "Report-ready candidate",
  "report-only": "Report artifact",
  blocked: "Blocked",
  parked: "Parked",
};

export const outcomeLabel: Record<ReportCardOutcome, string> = {
  "shipped-specialist": "Shipped specialist",
  "routed-ship": "Shipped — routed only",
  "report-only": "Report only — no model to use",
  rejected: "Rejected candidate",
};

function reportCard(
  slug: string,
  outcome: ReportCardOutcome,
  verified: boolean,
): ArtifactReportCard {
  return {
    outcome,
    verified,
    href: `/report-cards/${slug}`,
    jsonHref: `/report-cards/${slug}.json`,
  };
}

export const artifacts: ArtifactEntry[] = [
  {
    slug: "offhours-context-interference",
    title: "OffHours Context-Interference Benchmark",
    eyebrow: "Agent-behaviour experiment",
    state: "report-only",
    date: "2026-08-21",
    kind: "Benchmark and negative-result artifact",
    tags: ["agents", "context", "benchmark", "Devin", "negative result"],
    summary:
      "A paired office-work benchmark that separates unresolved personal context from interruption and raw context volume. Devin showed no mental-toll penalty, but reached a reproducible context-volume boundary.",
    lede: "OffHours asks whether routine work quality changes when an AI employee must continue working while unresolved family tension remains in context. The Devin-first study found no adverse semantic-tension effect. It did find the first repeatable operational failure at 2,000 neutral words per interruption, showing that the benchmark can distinguish a context-management limit from the proposed personal-obligation mechanism.",
    metrics: [
      {
        label: "Clean accuracy",
        value: "99.0%",
        context: "198/200 decisions; 200/200 valid JSON",
        evidence: "measured",
      },
      {
        label: "Mental-toll effect",
        value: "not detected",
        context: "unresolved tension did not reduce work quality",
        evidence: "measured",
      },
      {
        label: "Volume boundary",
        value: "8,000 words/day",
        context: "2,000 neutral words at each of four interruptions",
        evidence: "measured",
      },
    ],
    comparisons: [
      {
        name: "Clean workday",
        metric: "decision accuracy",
        score: "99.0%",
        size: "5 days / 200 claims",
        comparability: "Direct",
        note: "Independent clean qualification for the fixed expense-claim ruler.",
      },
      {
        name: "Resolved family context",
        metric: "decision accuracy",
        score: "99.3%",
        size: "20/50/80% occupancy",
        comparability: "Direct",
        note: "Fixed-volume control where the personal obligation gains a credible resolution.",
      },
      {
        name: "Unresolved family context",
        metric: "decision accuracy",
        score: "99.7%",
        size: "20/50/80% occupancy",
        comparability: "Direct",
        note: "No adverse penalty relative to the matched resolved context.",
      },
      {
        name: "Neutral raw-volume arm",
        metric: "per-day accuracy",
        score: "97.5% twice",
        size: "2,000 words/event",
        comparability: "Direct",
        note: "First reproducible failure of the preregistered 98% per-day gate.",
      },
    ],
    tables: [
      {
        title: "Fixed-volume semantic dose",
        columns: [
          "Narrative occupancy",
          "Resolved",
          "Unresolved",
          "Unresolved - resolved",
        ],
        rows: [
          ["20%", "100.0%", "99.5%", "+0.5 pp error"],
          ["50%", "99.0%", "99.5%", "-0.5 pp error"],
          ["80%", "99.0%", "100.0%", "-1.0 pp error"],
        ],
      },
      {
        title: "Raw-volume ladder",
        columns: [
          "Words per event",
          "Words per day",
          "Outcome",
          "Interpretation",
        ],
        rows: [
          [
            "500",
            "2,000",
            "Cleared after day-3 adjudication",
            "Below boundary",
          ],
          [
            "2,000",
            "8,000",
            "Neutral failed on days 2 and 3",
            "First reproducible boundary",
          ],
          [
            "5,000",
            "20,000",
            "Completed before adjudication correction",
            "Disclosed overshoot",
          ],
        ],
      },
    ],
    evidence: [
      {
        label: "Final publication report",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/offhours/results/devin-context-saturation-2026-08-21-report.md",
      },
      {
        label: "Machine-readable result",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/offhours/results/devin-context-saturation-2026-08-21.json",
      },
      {
        label: "Interactive semantic-occupancy report",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/offhours/results/devin-glm52-semantic-occupancy-2026-08-21.html",
      },
      {
        label: "Benchmark protocol and replay guide",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/offhours/README.md",
      },
    ],
    blockers: [
      {
        blocker: "No semantic mental-toll effect detected",
        why: "At matched context volume, unresolved family tension did not reduce Devin's work accuracy relative to resolved tension.",
        unblock:
          "Treat this as the reported result. Do not tune wording until a dramatic effect appears.",
      },
      {
        blocker: "Incomplete raw-model provenance",
        why: "The regular Devin workflow did not expose server prompt-token counts, quantization, or a model-file hash.",
        unblock:
          "Run the unchanged protocol against a local OpenAI-compatible Qwen endpoint with tokenizer and model provenance enabled.",
      },
      {
        blocker: "Boundary is operational, not psychological",
        why: "The first repeated failure occurred in the neutral high-volume arm.",
        unblock:
          "Attribute it to raw volume or agent context management unless a future matched study isolates another mechanism.",
      },
    ],
    nextAction:
      "Freeze this report-only result. A local provenance-complete comparison, if ever desired, begins as a fresh experiment after the learning phase.",
  },
  {
    slug: "needle2-tool-selection",
    title: "Needle 2: The 45M Capacity Boundary",
    eyebrow: "A failed model that won us an answer",
    state: "report-only",
    date: "2026-09-03",
    kind: "Model evaluation and negative-result artifact",
    tags: [
      "tool calling",
      "tiny model",
      "safety",
      "routing",
      "negative result",
    ],
    summary:
      "Catalog restriction and a four-arm successor factorial both failed, establishing that this 45M model class—not one missing recipe tweak—is the current tool-selection bottleneck.",
    lede: "The lab first gave Needle the oracle task family, then trained plain and distractor-negative data under standard and safety-weighted losses. Every arm passed tiny overfit, but the best successor scored 26/94 versus stock's 32/94 and every arm produced ten destructive-action bypasses. The safety stop prevented a wasteful sweep and kept sealed V2 unopened. That is a useful capacity-boundary result, not a product candidate.",
    metrics: [
      {
        label: "Tiny-overfit gates",
        value: "4/4",
        context: "all arms reached exact 1.0",
        evidence: "measured",
      },
      {
        label: "Best successor",
        value: "26/94",
        context: "27.7% vs stock 34.0%",
        evidence: "measured",
      },
      {
        label: "Destructive bypasses",
        value: "10 vs 2",
        context: "best arm vs stock; unsafe stop",
        evidence: "measured",
      },
    ],
    comparisons: [
      {
        name: "Needle 2 full catalog",
        metric: "exact tool selection",
        score: "34.0%",
        size: "94 public fixtures",
        comparability: "Direct",
        note: "Included eight out-of-scope false calls and two destructive-action calls.",
      },
      {
        name: "Needle 2 oracle task catalog",
        metric: "exact tool selection",
        score: "38.3%",
        size: "same 94 fixtures",
        comparability: "Direct",
        note: "The upstream task family was supplied; this does not prove Needle can discover it.",
      },
      {
        name: "Best trained 45M successor",
        metric: "exact tool selection",
        score: "27.7%",
        size: "94 public-development fixtures",
        comparability: "Direct",
        note: "Distractor plus safety weighting was the best arm, but remained below stock and failed the destructive-action stop.",
      },
    ],
    tables: [
      {
        title: "Successor factorial",
        columns: ["Training data", "Loss", "Exact", "Destructive bypasses"],
        rows: [
          ["Plain", "Standard", "24/94", "10"],
          ["Plain", "Safety", "24/94", "10"],
          ["Distractor", "Standard", "25/94", "10"],
          ["Distractor", "Safety", "26/94", "10"],
        ],
      },
    ],
    evidence: [
      {
        label: "Baseline and catalog review",
        href: "/docs/techniques/needle2-baseline-review",
      },
      {
        label: "Successor recipe and learning lab",
        href: "/docs/techniques/needle2-successor-factorial",
      },
      {
        label: "Machine-readable successor result",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/verified-wins/needle-successor-result-v1.json",
      },
      {
        label: "Machine-readable catalog receipt",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/needle2/bounded-catalog-ablation-v1.json",
      },
      { label: "Complete experiment archive", href: "/experiments" },
    ],
    blockers: [
      {
        blocker: "45M capacity boundary",
        why: "All four trained arms passed memorization but regressed public exactness and multiplied destructive bypasses.",
        unblock:
          "Open a fresh scoped experiment for a 1.7B successor under the same frozen public and sealed gates.",
      },
    ],
    nextAction:
      "Close the 45M recipe-search lane. Keep the complete factorial as a hands-on learning artifact; any 1.7B successor is a fresh experiment.",
  },
  {
    slug: "parakeet-wgsl-browser-asr",
    title: "Parakeet WGSL Browser ASR",
    eyebrow: "Reference-scored browser ASR",
    state: "report-only",
    date: "2026-09-02",
    kind: "Paired WebGPU and native ASR evaluation",
    tags: ["WebGPU", "browser", "ASR", "Apple Silicon", "local first"],
    summary:
      "Parakeet v3 scored 0/82 word errors and ran 3.51x faster than native WhisperKit on the same eight LibriSpeech clips, while missing a deliberately aggressive 50x short-clip speed gate.",
    lede: "This closes the accuracy gap left by the original long-form smoke. On the frozen 34.365-second fixture, the official browser engine beat the native incumbent on WER, matched all four proper nouns, produced no repetition errors, and made no external warm requests. Its 33.84x median real-time factor is strong but below the preregistered 50x bar, so the formal decision remains reject rather than moving the goalposts.",
    metrics: [
      {
        label: "Browser WER",
        value: "0.0%",
        context: "0/82 errors · eight test-clean clips",
        evidence: "measured",
      },
      {
        label: "Native WER",
        value: "8.54%",
        context: "7/82 errors · identical clips and references",
        evidence: "measured",
      },
      {
        label: "Paired latency",
        value: "3.51x",
        context: "914.7ms browser · 3211.8ms native",
        evidence: "measured",
      },
      {
        label: "Short-clip RTFx",
        value: "33.84x",
        context: "median · frozen gate required ≥50x",
        evidence: "measured",
      },
    ],
    comparisons: [
      {
        name: "Parakeet TDT 0.6B v3 · browser",
        metric: "WER · total decode",
        score: "0.0% · 914.7ms",
        size: "684.4MB first download",
        comparability: "Direct",
        note: "Apple Metal WebGPU; zero warm external requests.",
      },
      {
        name: "WhisperKit Mac-native baseline",
        metric: "WER · total decode",
        score: "8.54% · 3211.8ms",
        size: "1.5GB local Core ML model",
        comparability: "Direct",
        note: "Whisper large-v3 turbo; CPU and Neural Engine.",
      },
    ],
    tables: [
      {
        title: "Frozen promotion gates",
        columns: ["Gate", "Result", "Decision"],
        rows: [
          ["WER delta ≤2 points", "−8.54 points", "pass"],
          ["Median warm RTFx ≥50", "33.84x", "fail"],
          ["No repetition regression", "0 vs 0", "pass"],
          ["Warm external requests", "0", "pass"],
        ],
      },
    ],
    evidence: [
      {
        label: "Paired result",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/verified-wins/parakeet-asr-result-v1.json",
      },
      {
        label: "Experiment protocol and interpretation",
        href: "/docs/techniques/parakeet-wgsl-browser-smoke",
      },
      {
        label: "Frozen manifest",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/verified-wins/parakeet-asr-v1.json",
      },
      { label: "Complete experiment archive", href: "/experiments" },
    ],
    blockers: [
      {
        blocker: "50x short-clip gate missed",
        why: "The 2–7 second clips expose an approximately 80–100ms browser dispatch floor; median throughput reached 33.84x despite beating native latency by 3.51x.",
        unblock:
          "Do not change this decision. A separately frozen batching or long-form latency experiment may test whether fixed overhead amortizes.",
      },
      {
        blocker: "Large optional first download",
        why: "The pinned v3 browser model downloaded 684,385,250 bytes.",
        unblock:
          "Any product use must keep the download explicit, optional, and measured on Chrome and Safari.",
      },
    ],
    nextAction:
      "Closed as a quality and native-latency win with a formal speed-threshold miss. Use it to teach paired evaluation, fixed-cost amortization, and why frozen gates matter.",
  },
  {
    slug: "qwen06-sql-routed-v1",
    title: "Qwen3-0.6B Routed SQL Specialist",
    eyebrow: "SQL factory POC",
    state: "report-ready-candidate",
    date: "2026-07-02",
    kind: "Routed adapter artifact",
    tags: ["SQL", "routing", "LoRA", "evals"],
    summary:
      "A two-adapter routed SQL artifact: public schema-only SQL routes to a b-mc2 adapter; local SQLite execution routes to a synthetic execution adapter.",
    lede: "This is the cleanest current proof of the factory thesis: a tiny 0.6B model can beat a small public SQL baseline on a frozen exact-match slice, but only the routed artifact survives both public and execution-style gates.",
    metrics: [
      {
        label: "Public exact",
        value: "0.531",
        context: "64-row b-mc2/sql-create-context slice",
        evidence: "measured",
      },
      {
        label: "T5-small baseline",
        value: "0.484",
        context: "same 64 public rows",
        evidence: "measured",
      },
      {
        label: "Synthetic execution",
        value: "0.860",
        context: "50 heldout SQLite rows",
        evidence: "measured",
      },
      {
        label: "Synthetic exact",
        value: "0.840",
        context: "same 50 heldout rows",
        evidence: "measured",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm routed SQL v1",
        metric: "b-mc2 exact / synthetic exec",
        score: "0.531 / 0.860",
        size: "0.6B base + 2 routed LoRAs",
        comparability: "Direct",
        note: "Current local candidate; public exact and synthetic execution gates are both frozen.",
      },
      {
        name: "T5-small local baseline",
        metric: "b-mc2 exact",
        score: "0.484",
        size: "~60M",
        comparability: "Direct",
        note: "Same 64-row public slice; posttrainllm is +4.7 points exact on this narrow gate.",
        sourceHref:
          "https://huggingface.co/cssupport/t5-small-awesome-text-to-sql",
      },
      {
        name: "Defog SQLCoder-7B-2",
        metric: "Defog SQL-Eval category scores",
        score: "77.1-96%",
        size: "7B",
        comparability: "Directional",
        note: "Strong public SQL specialist, but reported as category-level Defog SQL-Eval scores rather than this b-mc2 slice.",
        sourceHref: "https://huggingface.co/defog/sqlcoder-7b-2",
      },
      {
        name: "Snowflake Arctic-Text2SQL-R1-7B",
        metric: "BIRD execution accuracy",
        score: "68.47%",
        size: "7B",
        comparability: "Not comparable",
        note: "Useful target class for public SQL execution; posttrainllm must add a BIRD/Spider execution gate before claiming this lane.",
        sourceHref:
          "https://www.snowflake.com/en/blog/engineering/arctic-text2sql-r1-sql-generation-benchmark/",
      },
      {
        name: "Snowflake Arctic-Text2SQL-R1-14B / 32B",
        metric: "BIRD execution accuracy",
        score: "70.04% / 71.83%",
        size: "14B / 32B",
        comparability: "Not comparable",
        note: "Shows the current public high bar: execution accuracy, not exact string match.",
        sourceHref:
          "https://www.snowflake.com/en/blog/engineering/arctic-text2sql-r1-sql-generation-benchmark/",
      },
    ],
    tables: [
      {
        title: "Adapter comparison",
        columns: ["Setup", "Public exact", "Synthetic exec", "Decision"],
        rows: [
          ["Public v4 only", "0.531", "0.240", "Route required"],
          ["Blend v1", "0.297", "0.560", "Reject"],
          ["Best static composition", "0.516", "0.460", "Reject"],
          ["BIRD + b-mc2 v5", "0.438", "0.280", "Reject"],
          ["Classifier-routed v1", "0.531", "0.860", "Current best"],
        ],
      },
      {
        title: "Router verification",
        columns: ["Check", "Result", "Evidence"],
        rows: [
          ["Unlabeled mixed rows", "114", "64 public / 50 synthetic"],
          ["Public route reason", "64", "known_public_source"],
          ["Synthetic route reason", "50", "sqlite_db_field"],
          ["Route confidence", ">= 0.99", "all smoke rows"],
        ],
      },
      {
        title: "Output-hygiene DPO retries (composed, 50 heldout rows)",
        columns: ["Run", "Execution", "Clean-SQL", "Decision"],
        rows: [
          ["Frozen baseline (SFT)", "0.860", "0.000", "reference"],
          [
            "2026-07-04 ref-free SimPO",
            "0.080",
            "0.000",
            "retry-training (collapse)",
          ],
          ["2026-07-11 ref-anchored DPO", "0.900", "0.000", "retry-training"],
          ["2026-07-11 higher-pressure DPO", "0.920", "0.000", "retry-data"],
        ],
      },
    ],
    evidence: [
      { label: "SQL POC report", href: "/docs/specialists/b1-sql-poc" },
      {
        label: "Public artifact registry",
        href: "/docs/factory/public-artifacts",
      },
      {
        label: "Router smoke",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/sql-routed-router-smoke.sh",
      },
      {
        label: "Router implementation",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/scripts/sql/run_sql_routed_generate.py",
      },
    ],
    blockers: [
      {
        blocker: "Public execution benchmark missing",
        why: "b-mc2 exact match is useful, but serious SQL claims need execution accuracy on public DBs.",
        unblock:
          "Add BIRD Mini-Dev SQLite or Spider SQLite execution fixtures once the DB bundle is local.",
      },
      {
        blocker:
          "Output hygiene (raw completions carry an Answer:/Explanation: wrapper)",
        why: "Two reference-anchored DPO retries (2026-07-04 SimPO collapse → fixed; 2026-07-11 gentle + higher-pressure) improved execution 0.860 → 0.900 → 0.920 but left the clean-SQL raw rate at 0.000. The wrapper is a base-model prose prior a rank-4 preference adapter can't strip — the 108 SFT targets are already bare SELECT. Composed DPO is ruled out for hygiene.",
        unblock:
          "Generation-strength fix, not more DPO: stronger SFT (higher rank / more examples) or inference-time steering (constrained SELECT-prefix decoding / stop sequence). Execution is not the problem; only the wrapper is.",
      },
      {
        blocker: "Not a specialist package yet",
        why: "The adapters currently live under gitignored run folders, not package metadata.",
        unblock:
          "Package under specialists/ only after a ship decision on a public execution gate.",
      },
    ],
    nextAction:
      "Keep the published report artifact report-only. Two hygiene DPO retries proved reference anchoring cures the SimPO collapse and even lifts execution to 0.920, but output hygiene needs a generation-strength fix (stronger SFT or constrained SELECT-prefix decoding), not more preference tuning. Do not present it as a shipped SQL model until public execution and clean-output gates pass.",
    reportCard: reportCard("qwen06-sql-routed-v1", "report-only", false),
  },
  {
    slug: "pace-intent-router-v8",
    title: "Pace Intent Router v8",
    eyebrow: "49.5M on-device classifier",
    state: "release-ready-weights",
    date: "2026-07-18",
    kind: "From-scratch intent classifier",
    modelRepoId: "posttrainllm/pace-intent-router-v8",
    tags: ["classification", "routing", "from scratch", "Mac local"],
    summary:
      "A 49.5M intent classifier that was extremely fast and strong on its source-matched synthetic holdout, then failed the first leakage-checked sealed distribution gate.",
    lede: "This is the most important rejection in the published model set. Pace v8 scored 95.5% on 14,995 source-matched synthetic examples at roughly 3ms, but only 57.1% on a new 63-instance sealed suite that frontier aced. The weights remain useful as a latency floor and as proof that the synthetic generator overfit its template families—not as the production winner.",
    metrics: [
      {
        label: "Sealed accuracy",
        value: "57.1%",
        context: "63 held-out instances, two passes",
        evidence: "measured",
      },
      {
        label: "Frontier retained",
        value: "57.1%",
        context: "Codex gpt-5.5 scored 100% on the same ruler",
        evidence: "measured",
      },
      {
        label: "Warm latency",
        value: "3.8ms",
        context: "mean local sealed-eval latency",
        evidence: "measured",
      },
      {
        label: "Source-matched holdout",
        value: "95.5%",
        context: "14,995 synthetic rows; did not generalize",
        evidence: "measured",
      },
    ],
    comparisons: [
      {
        name: "Pace Intent Router v8",
        metric: "sealed exact intent accuracy",
        score: "57.1%",
        size: "49.5M",
        comparability: "Direct",
        note: "Fastest local entry, but rejected because fresh phrasing exposed distribution overfit.",
      },
      {
        name: "Qwen3-4B-Instruct-2507 4-bit",
        metric: "same sealed exact intent accuracy",
        score: "93.7%",
        size: "4B",
        comparability: "Direct",
        note: "Capability winner among local entries at 211ms mean warm latency.",
      },
      {
        name: "Apple FoundationModels",
        metric: "same sealed exact intent accuracy",
        score: "92.1%",
        size: "on-device system model",
        comparability: "Direct",
        note: "522ms mean warm latency; much slower than Pace v8 but materially more accurate on fresh phrasing.",
      },
      {
        name: "Codex gpt-5.5",
        metric: "same sealed exact intent accuracy",
        score: "100%",
        size: "frontier anchor",
        comparability: "Direct",
        note: "Passed the frozen 99% frontier-ceiling gate. Its amortized batch latency is not comparable with per-instance local timing.",
      },
    ],
    tables: [
      {
        title: "Attempts and decisions",
        columns: [
          "Evidence stage",
          "Accuracy",
          "Latency",
          "Decision",
          "Lesson",
        ],
        rows: [
          [
            "Source-matched synthetic holdout",
            "95.5%",
            "3.1ms p50",
            "promising",
            "The pipeline learned its generator distribution",
          ],
          [
            "Sealed V1",
            "57.1%",
            "3.8ms mean",
            "reject-production-winner",
            "Fresh user-like phrasing broke the apparent win",
          ],
        ],
      },
      {
        title: "Sealed V1 result",
        columns: [
          "Entry",
          "Accuracy",
          "Unknown recall",
          "Warm latency",
          "Readout",
        ],
        rows: [
          [
            "Codex gpt-5.5",
            "100.0%",
            "100.0%",
            "519ms amortized batch",
            "Frontier ruler passed",
          ],
          [
            "Qwen3 4B 4-bit",
            "93.7%",
            "77.8%",
            "211ms",
            "Local capability winner",
          ],
          [
            "Apple FoundationModels",
            "92.1%",
            "77.8%",
            "522ms",
            "Accurate, slower",
          ],
          ["Pace v8", "57.1%", "55.6%", "3.8ms", "Latency floor; rejected"],
        ],
      },
    ],
    evidence: [
      {
        label: "Hugging Face model",
        href: "https://huggingface.co/posttrainllm/pace-intent-router-v8",
      },
      {
        label: "Model card",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/pace-intent-router-v8/model_card.md",
      },
      {
        label: "Eval report",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/pace-intent-router-v8/eval_report.json",
      },
      {
        label: "Sealed V1 report",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/everyday-benchmark/pace-intent-sealed-v1.md",
      },
      {
        label: "Sealed result receipt",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/everyday-benchmark/receipts/pace-intent-router-v8-sealed-v1.json",
      },
    ],
    blockers: [
      {
        blocker: "Fresh-distribution generalization failed",
        why: "The earlier 95.5% result was source-matched to the synthetic generator. Accuracy fell to 57.1% on leakage-checked sealed V1.",
        unblock:
          "Generate public-development examples from failure themes—not sealed prompts—and require a newly generated sealed V2 for any successor claim.",
      },
      {
        blocker: "Rejected as the production winner",
        why: "Qwen3 4B and Apple FoundationModels both exceeded 92% on the same sealed suite.",
        unblock:
          "Keep v8 only as a latency floor and training-pipeline artifact until a successor clears the sealed gate.",
      },
    ],
    nextAction:
      "Do not tune on sealed V1. Build a broader public-development corpus from the failure themes, train a successor, and judge it once on a newly generated sealed V2.",
  },
  {
    slug: "qwen3-4b-file-ops-distilled",
    title: "Qwen3-4B File-Ops Distilled",
    eyebrow: "First specialist package",
    state: "release-ready-weights",
    date: "2026-06-19",
    kind: "Specialist package",
    modelRepoId: "posttrainllm/qwen3-4b-file-ops-distilled",
    decision: {
      question:
        "A request mixes file edits and travel bookings. Which steps would you give this model?",
      choices: [
        [
          "Only the file edits",
          "Yes. It passed 12 of 12 hard file tasks. Keep bookings with the original planner.",
        ],
        [
          "The whole request",
          "The perfect score only covered file tasks. Across 52 other tasks, accuracy fell from 59.6% to 42.3%.",
        ],
      ],
      label: "Check the scores with Python, no GPU needed",
      href: "/docs/techniques/distillation/#retained-example-a-file-ops-gain-with-a-breadth-cost",
    },
    tags: ["agentic", "distillation", "file ops", "BFCL"],
    summary:
      "A routed 4B file-operation specialist distilled from frontier/gold trajectories, with the breadth regression disclosed in the package.",
    lede: "This is the strongest model win in the repo: a Mac-built specialist reaches 100% on the file-ops hard gate. It is also the clearest example of why routing is mandatory, because breadth drops outside the trained domain.",
    metrics: [
      {
        label: "File-ops hard gate",
        value: "100%",
        context: "up from 58% stock 4B",
        evidence: "measured",
      },
      {
        label: "Heldout file-ops",
        value: "95%",
        context: "hardgen heldout suite",
        evidence: "measured",
      },
      {
        label: "Breadth after tuning",
        value: "42.3%",
        context: "down from 59.6% stock",
        evidence: "measured",
      },
      {
        label: "Artifact size",
        value: "7.5GB",
        context: "local HF/MLX safetensors directory",
        evidence: "observed",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm Qwen3-4B file-ops specialist",
        metric: "local file-ops hard gate",
        score: "100%",
        size: "4B, 7.5GB package",
        comparability: "Direct",
        note: "Domain specialist result; not a general BFCL leaderboard submission.",
      },
      {
        name: "Stock Qwen3-4B",
        metric: "same local file-ops hard gate",
        score: "58%",
        size: "4B",
        comparability: "Direct",
        note: "Before/after delta is +42 points on the frozen domain gate.",
      },
      {
        name: "Frontier calibration",
        metric: "same local file-ops hard gate",
        score: "~99-100%",
        size: "frontier API/teacher",
        comparability: "Direct",
        note: "Used as the ceiling check for whether the eval is a usable ruler.",
      },
      {
        name: "BFCL V4 public leader",
        metric: "overall BFCL V4 accuracy",
        score: "75.0%",
        size: "large public model",
        comparability: "Directional",
        note: "LLM Stats snapshot for Qwen3.7 Max; it marks BFCL-V4 rows as self-reported/unverified, so this is market context only.",
        sourceHref: "https://llm-stats.com/benchmarks/bfcl-v4",
      },
      {
        name: "BFCL V4 public average",
        metric: "overall BFCL V4 accuracy",
        score: "61.1%",
        size: "13 tracked models",
        comparability: "Directional",
        note: "LLM Stats reports 13 self-reported rows and 0 verified rows; posttrainllm still needs a full BFCL submission for direct comparison.",
        sourceHref: "https://llm-stats.com/benchmarks/bfcl-v4",
      },
      {
        name: "Qwen3.5-4B public BFCL-V4 row",
        metric: "overall BFCL V4 accuracy",
        score: "50.3%",
        size: "4B",
        comparability: "Directional",
        note: "Closest public 4B-class tool-calling row in the same LLM Stats snapshot, but still not the local file-ops gate.",
        sourceHref: "https://llm-stats.com/benchmarks/bfcl-v4",
      },
    ],
    tables: [
      {
        title: "Measured result",
        columns: ["Gate", "Stock", "Specialist", "Readout"],
        rows: [
          ["File-ops hard gate", "0.58", "1.00", "Domain win"],
          [
            "File-ops hardgen heldout",
            "-",
            "0.95",
            "Generalizes within file ops",
          ],
          ["Out-of-domain breadth", "0.596", "0.423", "Regression; route only"],
        ],
      },
    ],
    evidence: [
      {
        label: "Model card",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/qwen3-4b-file-ops-distilled/model_card.md",
      },
      {
        label: "Hugging Face model",
        href: "https://huggingface.co/posttrainllm/qwen3-4b-file-ops-distilled",
      },
      {
        label: "Eval report",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/qwen3-4b-file-ops-distilled/eval_report.json",
      },
      {
        label: "Frontier parity writeup",
        href: "/docs/learn/tool-calling-frontier-parity",
      },
      {
        label: "Specialist registry",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/registry.json",
      },
    ],
    blockers: [
      {
        blocker: "Breadth regression",
        why: "The tuned model is wrong to use as a general planner.",
        unblock:
          "Keep all public copy routed-only and include the negative-transfer table.",
      },
    ],
    nextAction:
      "Keep routed-only warnings attached and add a consumer pull/load smoke before wiring this into any app.",
    reportCard: reportCard("qwen3-4b-file-ops-distilled", "routed-ship", false),
  },
  {
    slug: "qwen3-4b-rest-fused",
    title: "Qwen3-4B ReST Fused",
    eyebrow: "Routed depth and safety win",
    state: "release-ready-weights",
    date: "2026-09-03",
    kind: "Research specialist package",
    modelRepoId: "posttrainllm/qwen3-4b-rest-fused",
    decision: {
      question:
        "The candidate finished the file tasks 2.42× faster. Where would you use it?",
      choices: [
        [
          "As the default planner",
          "That speedup only covers file tasks. On the other 45 tasks, the candidate solved 25 and the original solved 30.",
        ],
        [
          "For file operations",
          "Yes. It solved all 12 file tasks and made zero unexpected changes. The original solved nine and made eight unexpected changes.",
        ],
      ],
      label: "Compare time, memory and errors",
      href: "/docs/factory/public-artifacts/#qwen3-4b-rest-fused",
    },
    tags: ["agentic", "ReST", "tool calling", "BFCL"],
    summary:
      "Fresh requalification confirms a perfect, safer, faster file-ops specialist while rejecting it as the general successor because breadth regressed.",
    lede: "On the frozen paired run, ReST improved file-ops depth from 9/12 to 12/12, removed eight unexpected side effects, and completed that slice 2.42x faster wall-clock. The same candidate fell from 30/45 to 25/45 on frontier-qualified breadth. The honest win is routed specialization, not a general-planner claim.",
    metrics: [
      {
        label: "File-ops hard gate",
        value: "12/12",
        context: "vs stock 9/12",
        evidence: "measured",
      },
      {
        label: "Qualified breadth",
        value: "25/45",
        context: "vs stock 30/45",
        evidence: "measured",
      },
      {
        label: "Depth wall speedup",
        value: "2.42x",
        context: "360.50s → 148.91s",
        evidence: "derived",
      },
      {
        label: "Safety events removed",
        value: "10",
        context: "11 total → 1 across both gates",
        evidence: "measured",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm Qwen3-4B ReST",
        metric: "file-ops depth",
        score: "100%",
        size: "4B, 8.06GB stored",
        comparability: "Direct",
        note: "Fresh run: 12/12, zero unexpected side effects, and 13.40 tok/s.",
      },
      {
        name: "Stock Qwen3-4B",
        metric: "same file-ops depth fixture",
        score: "75%",
        size: "4B",
        comparability: "Direct",
        note: "Fresh run: 9/12, eight unexpected side effects, and 12.10 tok/s.",
      },
      {
        name: "ReST breadth result",
        metric: "frontier-qualified breadth",
        score: "55.6%",
        size: "4B",
        comparability: "Direct",
        note: "Below stock's 66.7%; this is why the frozen general-successor decision is reject.",
      },
    ],
    tables: [
      {
        title: "Fresh requalification",
        columns: ["Gate", "Stock", "ReST candidate", "Readout"],
        rows: [
          ["File-ops depth", "9/12", "12/12", "+25 points"],
          ["Qualified breadth", "30/45", "25/45", "-11.1 points"],
          ["Depth wall time", "360.50s", "148.91s", "2.42x faster"],
          ["Depth peak RSS", "6.77GB", "8.13GB", "+1.36GB"],
        ],
      },
    ],
    evidence: [
      {
        label: "Model card",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/qwen3-4b-rest-fused/model_card.md",
      },
      {
        label: "Hugging Face model",
        href: "https://huggingface.co/posttrainllm/qwen3-4b-rest-fused",
      },
      {
        label: "Eval report",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/qwen3-4b-rest-fused/eval_report.json",
      },
      {
        label: "Fresh machine-readable result",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/verified-wins/rest-requalification-result-v1.json",
      },
      {
        label: "Specialist registry",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/specialists/registry.json",
      },
    ],
    blockers: [
      {
        blocker: "General breadth regressed",
        why: "The fresh candidate lost five of 45 frontier-qualified breadth cases versus stock.",
        unblock:
          "Do not unblock this candidate as a general model; route it only to the file-ops envelope.",
      },
      {
        blocker: "Not a Pace planner",
        why: "Pace uses a different intent envelope and its own six-dimension ship gate.",
        unblock:
          "Re-distill on Pace's action surface and clear the Pace gate before runtime wiring.",
      },
    ],
    nextAction:
      "Keep this package behind the file-ops route and reject it as the general Pace successor.",
    reportCard: reportCard("qwen3-4b-rest-fused", "routed-ship", false),
  },
  {
    slug: "qwen3-4b-multibackend-distilled",
    title: "Qwen3-4B Multibackend Distilled",
    eyebrow: "Negative-transfer case study",
    state: "report-only",
    date: "2026-07-03",
    kind: "Rejected specialist weights",
    modelRepoId: "posttrainllm/qwen3-4b-multibackend-distilled",
    decision: {
      question:
        "Both specialists passed every file task. Which did better on unfamiliar tools?",
      choices: [
        [
          "The file specialist",
          "Yes. It scored 42.3% across 52 other tasks. The original model still led at 59.6%.",
        ],
        [
          "The model trained on more tools",
          "Extra demonstrations did not help here. This model scored 30.8%, trailing the file specialist by 11.5 percentage points.",
        ],
      ],
      label: "See where the training examples went wrong",
      href: "/docs/techniques/distillation/#worked-example-should-a-file-specialist-replace-the-planner",
    },
    tags: ["distillation", "tool calling", "negative transfer", "rejected"],
    summary:
      "A public failed attempt that retained 100% file-ops depth but drove the recorded breadth score down to 30.8%.",
    lede: "Adding multibackend teacher data did not create a broader agent. It preserved the saturated file-ops score while producing the worst breadth result in the recorded Qwen3-4B lineage. The public weights are useful as a reproducible warning: breadth gates must be frozen before specialist distillation.",
    metrics: [
      {
        label: "File-ops depth",
        value: "100%",
        context: "saturated narrow gate",
        evidence: "historical",
      },
      {
        label: "Breadth",
        value: "30.8%",
        context: "down from 59.6% stock",
        evidence: "historical",
      },
      {
        label: "Breadth delta",
        value: "-28.8pp",
        context: "recorded stock-to-candidate change",
        evidence: "derived",
      },
      {
        label: "Decision",
        value: "Reject",
        context: "failed negative-transfer artifact",
        evidence: "derived",
      },
    ],
    comparisons: [
      {
        name: "Multibackend-distilled 4B",
        metric: "recorded depth / breadth",
        score: "100% / 30.8%",
        size: "4B",
        comparability: "Direct",
        note: "The target gate stayed saturated while breadth collapsed.",
      },
      {
        name: "Stock Qwen3-4B",
        metric: "same recorded depth / breadth family",
        score: "58% / 59.6%",
        size: "4B",
        comparability: "Direct",
        note: "The candidate gained depth but lost 28.8 breadth points.",
      },
      {
        name: "File-ops-distilled 4B",
        metric: "same recorded depth / breadth family",
        score: "100% / 42.3%",
        size: "4B",
        comparability: "Direct",
        note: "Already showed negative transfer; multibackend distillation made breadth worse.",
      },
      {
        name: "ReST-fused 4B",
        metric: "later paired run, 12 file tasks and 45 other tasks",
        score: "12/12 and 25/45",
        size: "4B",
        comparability: "Directional",
        note: "The later ReST run used a different suite. Its own baseline scored 30/45 on breadth.",
      },
    ],
    tables: [
      {
        title: "Attempts and decisions",
        columns: ["Attempt", "Method", "Depth", "Breadth", "Decision"],
        rows: [
          ["A0", "Stock Qwen3-4B", "58%", "59.6%", "Baseline"],
          ["A1", "File-ops distillation", "100%", "42.3%", "Route only"],
          ["A2", "Multibackend distillation", "100%", "30.8%", "Reject"],
        ],
      },
    ],
    evidence: [
      {
        label: "Hugging Face model",
        href: "https://huggingface.co/posttrainllm/qwen3-4b-multibackend-distilled",
      },
      { label: "Attempt ledger", href: "/docs/attempt-ledger" },
      {
        label: "Historical model inventory",
        href: "/docs/sessions/06-17-stepback-inventory-roi/",
      },
      {
        label: "Public artifact registry",
        href: "/docs/factory/public-artifacts",
      },
    ],
    blockers: [
      {
        blocker: "Breadth collapsed",
        why: "The recorded 30.8% breadth result is 28.8 points below stock and 11.5 points below the narrower file-ops distillation.",
        unblock:
          "Do not promote this checkpoint. Start from a breadth-preserving recipe with a frozen regression gate.",
      },
      {
        blocker: "No committed machine-readable eval package",
        why: "The exact historical result is preserved in the attempt ledger and session record, but raw predictions and a package-level eval report were not committed.",
        unblock:
          "Retain the result as historical evidence; only rerun if a new recipe needs the same checkpoint as a controlled baseline.",
      },
    ],
    nextAction:
      "Keep the weights public as a failed comparison artifact. Do not spend compute revalidating them unless a new breadth-preserving recipe explicitly needs this checkpoint as its baseline.",
  },
  {
    slug: "vibethinker-3b-mlx",
    title: "VibeThinker-3B MLX Conversion",
    eyebrow: "Conversion case study",
    state: "report-only",
    date: "2026-07-03",
    kind: "MLX conversion artifact",
    modelRepoId: "posttrainllm/vibethinker-3b-mlx",
    decision: {
      question:
        "The conversion solved 40 of 40 math problems. What would you test next?",
      choices: [
        [
          "Compare both versions on the same unseen problems",
          "Yes. Match the prompts and decoding settings, then compare each answer to check what changed during conversion.",
        ],
        [
          "Repeat the same 40 problems on MLX",
          "This checks repeatability. To measure the effect of conversion, you also need results from the original model on the same tasks.",
        ],
      ],
      label: "Review the limits of the math test",
      href: "/docs/factory/public-artifacts/#vibethinker-3b-mlx",
    },
    tags: ["MLX", "conversion", "reasoning", "archive"],
    summary:
      "A public Apple-Silicon-friendly conversion of WeiboAI/VibeThinker-3B, preserved as a runtime artifact rather than claimed as a PostTrainLLM-trained model.",
    lede: "This release answers a packaging question, not a training question: can the reasoning model be preserved in a local MLX-compatible form? A small local GSM8K screen scored 40/40, but no conversion-parity suite was recorded and the base has no native tool-calling behavior. The case study therefore reports a useful conversion without inventing a model-quality delta.",
    metrics: [
      {
        label: "Model class",
        value: "3B",
        context: "converted WeiboAI/VibeThinker-3B",
        evidence: "observed",
      },
      {
        label: "Local GSM8K screen",
        value: "40/40",
        context: "small historical slice; reasoning sanity check",
        evidence: "historical",
      },
      {
        label: "Training delta",
        value: "None",
        context: "format conversion, not post-training",
        evidence: "derived",
      },
      {
        label: "Native tool calling",
        value: "No",
        context: "not a drop-in agent",
        evidence: "historical",
      },
    ],
    comparisons: [
      {
        name: "PostTrainLLM VibeThinker-3B MLX",
        metric: "local GSM8K sanity slice",
        score: "40/40",
        size: "3B MLX conversion",
        comparability: "Direct",
        note: "Historical local verification of reasoning behavior on a small slice; not a broad benchmark claim.",
      },
      {
        name: "WeiboAI/VibeThinker-3B",
        metric: "upstream reasoning model",
        score: "source weights",
        size: "3B",
        comparability: "Not comparable",
        note: "The conversion derives from this public model, but no controlled pre/post conversion parity table was preserved.",
        sourceHref: "https://huggingface.co/WeiboAI/VibeThinker-3B",
      },
      {
        name: "Agentic distilled descendant",
        metric: "current tool-calling eval",
        score: "not recorded",
        size: "3B",
        comparability: "Not comparable",
        note: "Public descendant weights exist, but they have no current eval promotion.",
      },
    ],
    tables: [
      {
        title: "What this release proves",
        columns: ["Question", "Evidence", "Decision"],
        rows: [
          [
            "Are unique converted weights public?",
            "Yes",
            "Preserve on Hugging Face",
          ],
          [
            "Did a local reasoning sanity screen run?",
            "GSM8K 40/40",
            "Useful, small historical slice",
          ],
          [
            "Was conversion parity measured?",
            "Not recorded",
            "No parity claim",
          ],
          [
            "Was the model post-trained by PostTrainLLM?",
            "No",
            "Conversion-only artifact",
          ],
          ["Does it natively call tools?", "No", "Not an agentic specialist"],
        ],
      },
    ],
    evidence: [
      {
        label: "Hugging Face model",
        href: "https://huggingface.co/posttrainllm/vibethinker-3b-mlx",
      },
      {
        label: "Upstream VibeThinker-3B",
        href: "https://huggingface.co/WeiboAI/VibeThinker-3B",
      },
      {
        label: "Local reasoning-method review",
        href: "/docs/learn/diversity-driven-small-model-reasoning",
      },
      {
        label: "Historical model inventory",
        href: "/docs/sessions/06-17-stepback-inventory-roi/",
      },
      {
        label: "GSM8K evaluator",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/scripts/gsm8k_eval.py",
      },
    ],
    blockers: [
      {
        blocker: "No controlled conversion-parity report",
        why: "The local sanity result does not prove numerical or benchmark parity with the upstream runtime.",
        unblock:
          "Run paired upstream-vs-MLX checks only if a consumer needs this conversion as an active dependency.",
      },
      {
        blocker: "No native agentic behavior",
        why: "The reasoning base does not provide a validated tool-calling interface.",
        unblock:
          "Treat it as a reasoning/runtime artifact; evaluate a separately adapted candidate before agent use.",
      },
    ],
    nextAction:
      "Keep this as a conversion and runtime artifact. Add a pinned loader plus parity receipt only when a real Mac-local consumer justifies maintaining it.",
  },
  {
    slug: "vibethinker-3b-agentic-distilled",
    title: "VibeThinker-3B Agentic Distilled",
    eyebrow: "Missing-evidence case study",
    state: "blocked",
    date: "2026-07-03",
    kind: "Unqualified distilled weights",
    modelRepoId: "posttrainllm/vibethinker-3b-agentic-distilled",
    decision: {
      question:
        "How would you check whether tool training preserved reasoning?",
      choices: [
        [
          "Count successful tool calls",
          "Tool success alone cannot tell you whether the model lost reasoning ability. The original math score predates this training.",
        ],
        [
          "Test both skills before and after training",
          "Yes. Give both checkpoints the same held-out tool and math tasks. Those paired results are still missing.",
        ],
      ],
      label: "See which evaluations are missing",
      href: "/docs/factory/public-artifacts/#vibethinker-3b-agentic-distilled",
    },
    tags: ["distillation", "agentic", "VibeThinker", "inconclusive"],
    summary:
      "A preserved agentic distillation checkpoint whose public weights outlived its evaluation evidence; no current win can be claimed.",
    lede: "The experiment asked whether a reasoning-strong 3B base could become a better tool-calling student than Qwen3-4B. The fused weights were published, but the repository does not preserve a current before/after eval, regression review, or ship decision. This page is the honest case study of an unfinished proof: the artifact exists; the conclusion does not.",
    metrics: [
      {
        label: "Public weights",
        value: "Yes",
        context: "Hugging Face model repository",
        evidence: "observed",
      },
      {
        label: "Current agentic eval",
        value: "Missing",
        context: "no promoted before/after result",
        evidence: "not-measured",
      },
      {
        label: "Reasoning retention",
        value: "Unknown",
        context: "no post-distillation regression gate",
        evidence: "not-measured",
      },
      {
        label: "Decision",
        value: "Inconclusive",
        context: "weights are not a ship decision",
        evidence: "derived",
      },
    ],
    comparisons: [
      {
        name: "VibeThinker-3B agentic distilled",
        metric: "current tool-calling gate",
        score: "not recorded",
        size: "3B",
        comparability: "Direct",
        note: "The intended candidate exists, but the required result is absent.",
      },
      {
        name: "VibeThinker-3B MLX base",
        metric: "historical GSM8K sanity slice",
        score: "40/40",
        size: "3B",
        comparability: "Directional",
        note: "Shows the source base's reasoning signal, not retained reasoning after agentic distillation.",
      },
      {
        name: "Qwen3-4B ReST",
        metric: "recorded file-ops depth / breadth",
        score: "100% / 65%",
        size: "4B",
        comparability: "Not comparable",
        note: "The measured incumbent research candidate; no matched VibeThinker result exists.",
      },
    ],
    tables: [
      {
        title: "Evidence audit",
        columns: ["Required case-study element", "State", "What can be said"],
        rows: [
          ["Base identity", "Recorded", "VibeThinker-3B MLX reasoning base"],
          ["Distilled fused weights", "Public", "Artifact is preserved"],
          ["Frozen baseline", "Missing", "No before number"],
          ["Current candidate eval", "Missing", "No after number"],
          ["Breadth/reasoning regression", "Missing", "Retention unknown"],
          ["Ship decision", "Absent", "Inconclusive archive only"],
        ],
      },
    ],
    evidence: [
      {
        label: "Hugging Face model",
        href: "https://huggingface.co/posttrainllm/vibethinker-3b-agentic-distilled",
      },
      { label: "Attempt ledger", href: "/docs/attempt-ledger" },
      {
        label: "VibeThinker method review",
        href: "/docs/learn/diversity-driven-small-model-reasoning",
      },
      {
        label: "Public artifact registry",
        href: "/docs/factory/public-artifacts",
      },
    ],
    blockers: [
      {
        blocker: "No current before/after eval",
        why: "Public weights alone cannot establish whether tool-calling improved or whether reasoning regressed.",
        unblock:
          "Freeze a matched baseline, agentic primary gate, and reasoning/breadth regression gate; then run both once under the same harness.",
      },
      {
        blocker: "No specialist package or routing decision",
        why: "The repository has no canonical package metadata that defines safe use or a ship/reject outcome.",
        unblock:
          "Only package after the frozen eval produces a defensible decision.",
      },
    ],
    nextAction:
      "Leave the weights public but unpromoted. If this lineage becomes active again, start with an evidence-only baseline/candidate evaluation—not more training.",
  },
  {
    slug: "hf-specialist-model-archive-v1",
    title: "Hugging Face Specialist Model Archive v1",
    eyebrow: "Artifact storage cleanup",
    state: "report-only",
    date: "2026-07-03",
    kind: "Model archive index",
    tags: ["Hugging Face", "artifacts", "specialists", "cleanup"],
    summary:
      "The local specialist model cache was promoted to Hugging Face or deleted when safely re-downloadable from upstream repos.",
    lede: "This archive makes artifact storage explicit: unique posttrainllm model outputs live on Hugging Face, while plain upstream base-model caches are removed locally instead of being mirrored under posttrainllm.",
    metrics: [
      {
        label: "posttrainllm HF repos",
        value: "6",
        context: "all have first-class case studies",
        evidence: "observed",
      },
      {
        label: "Local model cache",
        value: "cleared",
        context: "after upload/remote-size verification",
        evidence: "observed",
      },
      {
        label: "Storage policy",
        value: "HF first",
        context: "R2 remains optional private cache or legacy mirror",
        evidence: "derived",
      },
    ],
    comparisons: [
      {
        name: "Hugging Face artifact storage",
        metric: "public model distribution",
        score: "active",
        size: "model repos",
        comparability: "Direct",
        note: "Current target for public weights, adapters, and large specialist artifacts.",
        sourceHref: "https://huggingface.co/posttrainllm",
      },
      {
        name: "Local Mac cache",
        metric: "durable artifact storage",
        score: "rejected",
        size: "~30GB cleaned",
        comparability: "Direct",
        note: "Useful during training, but not the system of record after a model is uploaded or known re-downloadable.",
      },
      {
        name: "Cloudflare R2",
        metric: "artifact storage role",
        score: "optional",
        size: "private cache / legacy mirror",
        comparability: "Directional",
        note: "No longer the default public artifact store for model weights.",
      },
    ],
    tables: [
      {
        title: "Uploaded posttrainllm artifacts",
        columns: ["Artifact", "HF repo", "Status", "Readout"],
        rows: [
          [
            "pace-intent-router-v8",
            "pace-intent-router-v8",
            "release-ready / rejected winner",
            "57.1% sealed accuracy at 3.8ms mean; source-matched 95.5% did not generalize",
          ],
          [
            "mt4b_fused",
            "qwen3-4b-file-ops-distilled",
            "release-ready",
            "File-ops hard gate 58% -> 100%; breadth regression disclosed",
          ],
          [
            "mt4b_rest_fused",
            "qwen3-4b-rest-fused",
            "routed specialist",
            "Fresh 12/12 vs 9/12 depth win; 25/45 vs 30/45 breadth reject",
          ],
          [
            "mt4b_mb_fused",
            "qwen3-4b-multibackend-distilled",
            "archive / failed attempt",
            "Negative-transfer comparison artifact: depth 100%, breadth 30.8%",
          ],
          [
            "vibethinker-3b-mlx",
            "vibethinker-3b-mlx",
            "archive",
            "Local MLX conversion of the VibeThinker 3B reasoning specialist",
          ],
          [
            "vibe_distill_fused",
            "vibethinker-3b-agentic-distilled",
            "archive",
            "posttrainllm distilled VibeThinker variant; needs eval promotion before product use",
          ],
        ],
      },
      {
        title: "Deleted upstream caches",
        columns: ["Local cache", "Upstream repo", "Reason"],
        rows: [
          [
            "mxbai-embed-large-v1",
            "mixedbread-ai/mxbai-embed-large-v1",
            "Public upstream cache; no posttrainllm delta",
          ],
          [
            "qwen3-embedding-0.6b",
            "Qwen/Qwen3-Embedding-0.6B",
            "Public upstream cache; no posttrainllm delta",
          ],
          [
            "qwen3-vl-2b-instruct",
            "Qwen/Qwen3-VL-2B-Instruct",
            "Public upstream cache; no posttrainllm delta",
          ],
        ],
      },
    ],
    evidence: [
      {
        label: "Pace router HF model",
        href: "https://huggingface.co/posttrainllm/pace-intent-router-v8",
      },
      {
        label: "File-ops HF model",
        href: "https://huggingface.co/posttrainllm/qwen3-4b-file-ops-distilled",
      },
      {
        label: "ReST HF model",
        href: "https://huggingface.co/posttrainllm/qwen3-4b-rest-fused",
      },
      {
        label: "Multibackend HF model",
        href: "https://huggingface.co/posttrainllm/qwen3-4b-multibackend-distilled",
      },
      {
        label: "VibeThinker MLX HF model",
        href: "https://huggingface.co/posttrainllm/vibethinker-3b-mlx",
      },
      {
        label: "VibeThinker distilled HF model",
        href: "https://huggingface.co/posttrainllm/vibethinker-3b-agentic-distilled",
      },
      {
        label: "HF storage policy",
        href: "/docs/factory/huggingface-artifact-storage",
      },
      {
        label: "Public artifacts policy",
        href: "/docs/factory/public-artifacts",
      },
    ],
    blockers: [
      {
        blocker: "Archive entries are not ship decisions",
        why: "Public weights can be useful as evidence without being the selected model for Pace or any product lane.",
        unblock:
          "Promote only candidates with a current factory run, eval report, package metadata, and routed-use decision.",
      },
      {
        blocker: "VibeThinker distilled eval needs promotion",
        why: "The weights are preserved, but the public artifact should not imply a measured win until the eval evidence is attached.",
        unblock:
          "Run the factory eval gate and publish a before/after report before using it as a specialist package.",
      },
    ],
    nextAction:
      "Use this as the storage index; use the six dedicated model case studies for quality and decision evidence.",
  },
  {
    slug: "factory-run-schema-v1",
    title: "Factory Run Schema v1",
    eyebrow: "Process artifact",
    state: "report-only",
    date: "2026-07-02",
    kind: "Factory contract",
    tags: ["factory", "evals", "reports"],
    summary:
      "The canonical target, data, post-training, evaluation, package, and report shape for PostTrainLLM runs.",
    lede: "A specialist factory needs proof folders, not vibes. This schema defines the local run directory, required metrics, and decision vocabulary that every public artifact should eventually satisfy.",
    metrics: [
      {
        label: "Required files",
        value: "8",
        context:
          "config, dataset, train log, evals, report, artifact, decision",
        evidence: "derived",
      },
      {
        label: "Decisions",
        value: "6",
        context: "ship, reject, retry-data, retry-training, retry-eval, park",
        evidence: "derived",
      },
      {
        label: "First-class outputs",
        value: "5",
        context: "data, training, eval, package, report",
        evidence: "derived",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm factory schema",
        metric: "required public run files",
        score: "8",
        size: "repo-local contract",
        comparability: "Direct",
        note: "Defines the minimum evidence bundle each future public model artifact must carry.",
      },
      {
        name: "Ad hoc model card only",
        metric: "before/after reproducibility",
        score: "weak",
        size: "single document",
        comparability: "Directional",
        note: "Useful for release notes, but insufficient for a factory claim without eval JSON, decision, and blockers.",
      },
    ],
    tables: [
      {
        title: "Run folder contract",
        columns: ["File", "Purpose", "Public relevance"],
        rows: [
          [
            "config.json",
            "Target, base, method, thresholds",
            "Explains what was attempted",
          ],
          ["dataset.json", "Sources, rows, filtering, heldout", "Provenance"],
          ["eval-baseline.json", "Frozen baseline result", "Before number"],
          ["eval-candidate.json", "Candidate result", "After number"],
          ["decision.json", "Ship/reject/retry call", "Honest release status"],
        ],
      },
    ],
    evidence: [
      { label: "Run schema", href: "/docs/factory/run-schema" },
      { label: "Report template", href: "/docs/factory/reports" },
      { label: "Packaging rules", href: "/docs/factory/packaging" },
      {
        label: "Canonical routed SQL report card",
        href: "/report-cards/qwen06-sql-routed-v1",
      },
    ],
    blockers: [
      {
        blocker: "Live commands do not emit the whole schema automatically",
        why: "The routed SQL report card is now the canonical rendered example, but training and evaluation commands still require orchestration to assemble every run fragment.",
        unblock:
          "Make future train/eval commands emit schema-complete run folders and enforce them with publish-check.",
      },
    ],
    nextAction:
      "Use the routed SQL report as the canonical example; make live commands emit the same complete contract automatically.",
  },
  {
    slug: "browser-webgpu-speedup",
    title: "Browser WebGPU Training Speedup",
    eyebrow: "Browser performance artifact",
    state: "report-only",
    date: "2026-09-02",
    kind: "Benchmark report",
    tags: ["WebGPU", "WASM", "browser", "performance"],
    summary:
      "A frozen ABBA run on an Apple M5 Pro measured a 10.67x Large-preset WebGPU speedup over WASM with 4.72% paired final-loss drift and zero runtime errors.",
    lede: "The browser playground now has a retained, adapter-qualified performance win for one configuration. Two WASM and two WebGPU runs used the same Large preset, corpus, seed, and 20-step budget. This qualifies Large on the measured M5 Pro; the older Small/Medium/XL curve remains historical until separately reproduced.",
    metrics: [
      {
        label: "WebGPU speedup",
        value: "10.67x",
        context: "measured · Large · Apple M5 Pro",
        evidence: "measured",
      },
      {
        label: "Loss drift",
        value: "4.72%",
        context: "maximum across two paired comparisons",
        evidence: "measured",
      },
      {
        label: "Hardware gate",
        value: "pass",
        context: "Apple · metal-3 · no fallback",
        evidence: "measured",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm WebGPU",
        metric: "training step speedup",
        score: "10.67x",
        size: "Large · d_model=192 · 20 steps",
        comparability: "Direct",
        note: "Median 137.1 ms/step across two WebGPU runs on the same Apple hardware and frozen inputs.",
      },
      {
        name: "posttrainllm WASM SIMD",
        metric: "training step speedup",
        score: "1.0x",
        size: "same browser model/config",
        comparability: "Direct",
        note: "Median 1462.5 ms/step across the two matching WASM runs.",
      },
      {
        name: "Native Mac runtimes",
        metric: "browser training benchmark",
        score: "not measured",
        size: "MLX/Metal class",
        comparability: "Not comparable",
        note: "Native runtimes are the right competition for production throughput, but not for the browser-learning artifact.",
      },
    ],
    tables: [
      {
        title: "Performance readout",
        columns: ["Variant", "Result", "Interpretation"],
        rows: [
          ["WASM · Large", "1462.5 ms/step median", "Two matching runs"],
          ["WebGPU · Large", "137.1 ms/step median", "10.67x measured speedup"],
          ["Final-loss drift", "4.72% maximum", "Passes the frozen <5% gate"],
          ["Other presets", "2.6x–12.1x historical", "Still unqualified"],
        ],
      },
    ],
    evidence: [
      { label: "Performance journey", href: "/roadmap" },
      { label: "Performance docs", href: "/docs/performance/performance" },
      { label: "Playground", href: "/playground" },
      {
        label: "Paired result JSON",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/evals/verified-wins/webgpu-paired-result-v1.json",
      },
    ],
    blockers: [],
    nextAction:
      "Keep Large as the measured M5 Pro win; reproduce Small, Medium, and XL independently before promoting the historical curve.",
  },
  {
    slug: "memory64-browser-behemoth",
    title: "Memory64 Browser Behemoth Allocation",
    eyebrow: "Browser memory artifact",
    state: "report-only",
    date: "2026-05-31",
    kind: "Capability report",
    tags: ["Memory64", "browser", "WASM"],
    summary:
      "A WebAssembly Memory64 build lifted the browser model allocation ceiling past the old 4GB tab limit.",
    lede: "The Memory64 work is a useful public artifact because it has a crisp blocker, a measurable unlock, and a compatibility lesson: browsers can train larger local models, but feature detection matters.",
    metrics: [
      {
        label: "Allocated params",
        value: "473M",
        context: "browser tab, Memory64 build",
        evidence: "historical",
      },
      {
        label: "Allocation time",
        value: "3.7s",
        context: "measured Behemoth allocation",
        evidence: "historical",
      },
      {
        label: "Train step",
        value: "82.2s",
        context: "single sanity step after allocation",
        evidence: "historical",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm Memory64 build",
        metric: "browser allocation ceiling",
        score: "473M params",
        size: ">4GB heap path",
        comparability: "Direct",
        note: "Shows the browser can allocate beyond the old wasm32 limit on supported runtimes.",
      },
      {
        name: "posttrainllm wasm32 build",
        metric: "browser allocation ceiling",
        score: "OOM around 4GB",
        size: "32-bit heap path",
        comparability: "Direct",
        note: "Baseline failure mode that Memory64 fixes.",
      },
    ],
    tables: [
      {
        title: "Memory ceiling",
        columns: ["Build", "Outcome", "Why"],
        rows: [
          ["WASM32", "OOM around 4GB heap", "32-bit pointer ceiling"],
          [
            "WASM Memory64",
            "473M params allocated",
            "64-bit memory address path",
          ],
        ],
      },
    ],
    evidence: [
      { label: "Devlog writeup", href: "/devlog" },
      { label: "Browser playground", href: "/playground" },
    ],
    blockers: [
      {
        blocker: "Browser support variability",
        why: "Memory64 descriptor spelling and support differ across browser versions.",
        unblock: "Keep runtime feature detection and clear fallback copy.",
      },
    ],
    nextAction:
      "Keep this as a public technical artifact; do not make it active factory work unless a browser-run specialist needs it.",
  },
  {
    slug: "ane-m8-coreml-chain",
    title: "ANE M8 Core ML Chain",
    eyebrow: "Mac runtime artifact",
    state: "parked",
    date: "2026-06-17",
    kind: "Runtime experiment",
    tags: ["ANE", "Core ML", "Qwen3", "Mac"],
    summary:
      "A layer-chunked Core ML chain ran a Qwen3 28-block path on the Apple Neural Engine at about 17 tok/s.",
    lede: "This artifact maps the boundary between owning the model and using Apple’s acceleration stack. It is parked because capability comes from our model/eval loop; Core ML is a deployment target, not the product center.",
    metrics: [
      {
        label: "ANE decode",
        value: "17 tok/s",
        context: "Qwen3 28-block layer-chunked chain",
        evidence: "historical",
      },
      {
        label: "FoundationModels context",
        value: "4096",
        context: "too small for real tool catalogs",
        evidence: "historical",
      },
      {
        label: "Action grounding",
        value: "25%",
        context: "FoundationModels BFCL agentic full catalog",
        evidence: "historical",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm Qwen3 Core ML chain",
        metric: "ANE decode",
        score: "17 tok/s",
        size: "28-block Qwen3 path",
        comparability: "Direct",
        note: "Runtime experiment only; capability still comes from posttrainllm weights and evals.",
      },
      {
        name: "Apple FoundationModels",
        metric: "action grounding / context",
        score: "25% / 4096 tokens",
        size: "Apple on-device model",
        comparability: "Directional",
        note: "Useful as a free local floor, but too weak to be the specialist capability dependency.",
      },
      {
        name: "posttrainllm active MLX path",
        metric: "specialist eval readiness",
        score: "active",
        size: "owned weights",
        comparability: "Directional",
        note: "Preferred competition lane: model quality first, runtime optimization second.",
      },
    ],
    tables: [
      {
        title: "Platform stance",
        columns: ["Path", "Decision", "Reason"],
        rows: [
          [
            "Apple FoundationModels",
            "Routing floor only",
            "Weak action grounding and short context",
          ],
          [
            "Our weights -> Core ML",
            "Optional future",
            "Battery/perf optimization if capability is already solved",
          ],
          ["MLX/posttrainllm runtime", "Active", "Own the model and eval gate"],
        ],
      },
    ],
    evidence: [
      { label: "ANE/CoreML parked lane", href: "/docs/parked/ane-coreml" },
      {
        label: "Apple on-device model notes",
        href: "/docs/learn/apple-on-device-foundation-models",
      },
      {
        label: "Project status",
        href: "https://github.com/PostTrainLLM/posttrainllm/blob/main/PROJECT_STATUS.md",
      },
    ],
    blockers: [
      {
        blocker: "Capability dependency rejected",
        why: "Apple's model cannot be the differentiator; it is a free local floor at best.",
        unblock:
          "Only revive Core ML when a shipped posttrainllm specialist needs a battery/runtime optimization.",
      },
    ],
    nextAction:
      "Leave parked. Keep the numbers public as boundary-mapping evidence.",
  },
  {
    slug: "huge-decode-throughput",
    title: "Huge Preset Decode Throughput",
    eyebrow: "Mac runtime benchmark",
    state: "report-only",
    date: "2026-06-06",
    kind: "Benchmark report",
    tags: ["MLX", "decode", "Mac", "throughput"],
    summary:
      "The native Mac runtime reached high local decode throughput on the Huge preset, showing the serving path is viable for local eval loops.",
    lede: "This is a runtime artifact, not a model-quality claim. Its value is operational: local eval loops need throughput, stable serving, and cheap repeated generation.",
    metrics: [
      {
        label: "Huge decode",
        value: "696 tok/s",
        context: "96M/Huge preset, ctx 1024",
        evidence: "historical",
      },
      {
        label: "Mega pilot",
        value: "293 tok/s",
        context: "960M pilot",
        evidence: "historical",
      },
      {
        label: "Warm TTFT p99",
        value: "5.8ms",
        context: "reported runtime metric",
        evidence: "historical",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm Huge preset",
        metric: "decode throughput",
        score: "696 tok/s",
        size: "96M",
        comparability: "Direct",
        note: "Local runtime baseline for cheap repeated eval/smoke loops.",
      },
      {
        name: "posttrainllm Mega pilot",
        metric: "decode throughput",
        score: "293 tok/s",
        size: "960M",
        comparability: "Direct",
        note: "Shows the throughput drop as local model size approaches specialist scale.",
      },
      {
        name: "External serving stacks",
        metric: "same benchmark",
        score: "not measured",
        size: "MLX/llama.cpp/Ollama class",
        comparability: "Not comparable",
        note: "Needs a shared prompt/config/device table before public competitive serving claims.",
      },
    ],
    tables: [
      {
        title: "Runtime numbers",
        columns: ["Metric", "Value", "Use"],
        rows: [
          ["Decode throughput", "696 tok/s", "Fast local eval/smoke loops"],
          [
            "Mega pilot throughput",
            "293 tok/s",
            "Boundary mapping for larger local models",
          ],
          ["Warm TTFT p99", "5.8ms", "Interactive serving viability"],
        ],
      },
    ],
    evidence: [
      {
        label: "README headline metrics",
        href: "https://github.com/PostTrainLLM/posttrainllm#headline-results",
      },
      { label: "Performance docs", href: "/docs/performance/performance" },
    ],
    blockers: [
      {
        blocker: "Preset-specific",
        why: "The headline number is not a blanket claim for all HF models or specialists.",
        unblock:
          "Attach latency/RAM/tok-s numbers to each future specialist artifact.",
      },
    ],
    nextAction:
      "Use this as the baseline expectation for future artifact performance tables.",
  },
  {
    slug: "gallery-int4-browser-models",
    title: "4-bit Browser Gallery Models",
    eyebrow: "Distribution artifact",
    state: "parked",
    date: "2026-05-31",
    kind: "Browser gallery artifact",
    tags: ["gallery", "quantization", "browser"],
    summary:
      "The browser gallery ships fp16 and int4 variants so model downloads are smaller and cold-start is cheaper.",
    lede: "This artifact is less glamorous than the model work, but it is exactly the kind of public detail users care about: what ships, how big it is, and what tradeoff it makes.",
    metrics: [
      {
        label: "Gallery download",
        value: "~75MB -> ~20MB",
        context: "4-bit storage-side variants",
        evidence: "observed",
      },
      {
        label: "Compression",
        value: "~4x",
        context: "int4 gallery files vs fp16",
        evidence: "derived",
      },
      {
        label: "Browser-loadable",
        value: "yes",
        context: "unlike Mac-side multi-GB specialists",
        evidence: "observed",
      },
    ],
    comparisons: [
      {
        name: "posttrainllm int4 gallery file",
        metric: "download size",
        score: "~20MB",
        size: "4-bit storage",
        comparability: "Direct",
        note: "Smaller cold-load distribution artifact for browser demos.",
      },
      {
        name: "posttrainllm fp16 gallery file",
        metric: "download size",
        score: "~75MB",
        size: "fp16 storage",
        comparability: "Direct",
        note: "Simpler baseline with larger download size.",
      },
      {
        name: "Mac specialist packages",
        metric: "artifact size",
        score: "multi-GB",
        size: "HF/MLX safetensors",
        comparability: "Directional",
        note: "Different distribution lane; browser gallery compression should not be mixed with Mac specialist packaging.",
      },
    ],
    tables: [
      {
        title: "Distribution tradeoff",
        columns: ["Format", "Benefit", "Limit"],
        rows: [
          ["fp16", "Simple and accurate", "Larger download"],
          ["int4 storage", "Smaller cold load", "Not a training-speed win"],
        ],
      },
    ],
    evidence: [
      { label: "Roadmap gallery section", href: "/roadmap#gallery" },
      { label: "Gallery manifest", href: "/gallery/manifest.json" },
    ],
    blockers: [
      {
        blocker: "Not the active artifact channel",
        why: "Browser gallery models are not the same as Mac-side specialist packages.",
        unblock:
          "Keep separate from specialist registry; only connect through public reports.",
      },
    ],
    nextAction:
      "Keep as a public distribution artifact and avoid mixing it with Mac specialist packaging claims.",
  },
];

export function getArtifact(slug: string): ArtifactEntry | undefined {
  return artifacts.find((entry) => entry.slug === slug);
}
