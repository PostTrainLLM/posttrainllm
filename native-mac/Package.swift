// swift-tools-version: 6.1
//
// posttrainllm — native macOS app.
//
// The package is split into a library target (`TinyGPTIO`) that owns the
// `.tinygpt` file-format reader/writer and an executable (`posttrainllm`) that
// exposes a CLI today (`inspect`, `validate`) and will host the SwiftUI app
// once the file-format + model parity milestones land.
//
// MLX-Swift gets wired in once the M2 (forward-pass numerics parity)
// milestone starts; M1 (file format) is pure Foundation + Swift stdlib.

import PackageDescription

let package = Package(
    name: "posttrainllm",
    platforms: [.macOS(.v14)],
    products: [
        .library(name: "TinyGPTIO", targets: ["TinyGPTIO"]),
        .library(name: "TinyGPTModel", targets: ["TinyGPTModel"]),
        .library(name: "TinyGPTBench", targets: ["TinyGPTBench"]),
        .library(name: "TinyGPTServe", targets: ["TinyGPTServe"]),
        // TinyGPTData — HuggingFace Datasets Hub client + format
        // converters. Pure Foundation; deliberately depends on nothing
        // else so the CLI `download-dataset` subcommand boots fast and
        // we can unit-test the registry / format detector without
        // pulling MLX. See docs/integrations/hf_datasets_integration.md.
        .library(name: "TinyGPTData", targets: ["TinyGPTData"]),
        // TinyGPTCheck — read-only Hugging Face model compatibility
        // checker (issue #156). Pure Foundation + TinyGPTIO/TinyGPTData so
        // the SAME inspection service + report schema backs both the
        // `model-check` CLI and the app's Check panel, and its tests run
        // under plain `swift test` without Metal.
        .library(name: "TinyGPTCheck", targets: ["TinyGPTCheck"]),
        // posttrainllm-mlxrun — sibling executable, MLX-Swift-LM runner
        // invoked as a subprocess by `posttrainllm model-run`.
        .executable(name: "posttrainllm-mlxrun", targets: ["MLXRun"]),
        // TinyGPTRun — the executor half of model-check (issue #157):
        // picks the best *installed* runtime from the report (native,
        // mlx-swift, mlx-lm, ollama, lms, llama-cli), runs a bounded
        // sample as a subprocess, and verifies rather than predicts.
        // Pure Foundation + the check library so runner planning is
        // unit-testable without Metal.
        .library(name: "TinyGPTRun", targets: ["TinyGPTRun"]),
        // TinyGPTScreen — Mac screen-reading scaffold (Wave 2.6).
        // ScreenCaptureKit window capture + macOS Accessibility (AX) tree
        // reader. Pure Foundation + ScreenCaptureKit + ApplicationServices;
        // deliberately holds no model dependencies so it stays linkable
        // from any CLI subcommand (and so the agent can call it before
        // any model is loaded). The vision-encoder/ViT half (consuming
        // PNG → tokens) is intentionally NOT in this target.
        .library(name: "TinyGPTScreen", targets: ["TinyGPTScreen"]),
        .executable(name: "posttrainllm", targets: ["TinyGPT"]),
        .executable(name: "TinyGPTApp", targets: ["TinyGPTApp"]),
    ],
    dependencies: [
        .package(url: "https://github.com/sass-maker/ui-library", revision: "580a30e6dac470bbf45c9c4661c76169715cf538"),
        // First-party foreground session measurement for the opt-in Mac app setting.
        .package(url: "https://github.com/sass-maker/app-health", exact: "0.1.0"),
        // MLX-Swift — Apple ML primitives for Apple Silicon. Pinned to a
        // recent stable; bump the lower bound as the API stabilises.
        .package(url: "https://github.com/ml-explore/mlx-swift", from: "0.31.4"),
        // HuggingFace's canonical Swift tokenizer library. Supports BPE,
        // SentencePiece, tiktoken-style; used by mlx-swift-examples and
        // every production Swift LLM project. We use it for the HF model
        // loading path; our from-scratch byte-level path doesn't need it.
        .package(url: "https://github.com/huggingface/swift-transformers", from: "1.3.0"),
        // MLX-Swift-LM — Apple's maintained HF model implementations for
        // MLX (LLM + VLM + embedders). model-run's Swift-native runner
        // for architectures our own loader doesn't cover (MoE, VLM,
        // wide quant table); replaces the python3 mlx_lm subprocess.
        .package(url: "https://github.com/ml-explore/mlx-swift-lm", from: "3.31.4"),
        // swift-huggingface — HubClient for MLX-Swift-LM's downloader
        // bridge (declared explicitly so MLXRun can import it).
        .package(url: "https://github.com/huggingface/swift-huggingface", from: "0.9.0"),
    ],
    targets: [
        .target(
            name: "TinyGPTIO"
        ),
        // Pure-Foundation HF Datasets Hub client. Lives outside
        // TinyGPTModel so it does not drag MLX into CLI subcommands
        // that only need to fetch + convert text (download-dataset,
        // list-datasets).
        .target(
            name: "TinyGPTData"
        ),
        // See the library declaration above for rationale. This target is
        // pure Foundation + ScreenCaptureKit + ApplicationServices (linked
        // via the AppKit umbrella through Foundation autolinking) — no MLX,
        // no model code. Build constraint: macOS 14 (already the package
        // platform floor), which has the SCContentFilter(desktopIndependent
        // Window:) initialiser we use.
        .target(
            name: "TinyGPTScreen"
        ),
        .target(
            name: "TinyGPTCheck",
            dependencies: ["TinyGPTIO", "TinyGPTData"]
        ),
        // See the library declaration above for rationale. Pure
        // Foundation + the check library's report types — every runner
        // is an external subprocess, so this target needs no MLX.
        .target(
            name: "TinyGPTRun",
            dependencies: ["TinyGPTCheck", "TinyGPTData"]
        ),
        .target(
            name: "TinyGPTModel",
            dependencies: [
                "TinyGPTIO",
                .product(name: "MLX", package: "mlx-swift"),
                .product(name: "MLXNN", package: "mlx-swift"),
                .product(name: "MLXOptimizers", package: "mlx-swift"),
                .product(name: "MLXRandom", package: "mlx-swift"),
                .product(name: "MLXFast", package: "mlx-swift"),
                .product(name: "Tokenizers", package: "swift-transformers"),
                .product(name: "Hub", package: "swift-transformers"),
            ]
        ),
        .target(
            name: "TinyGPTBench",
            dependencies: [
                "TinyGPTIO",
                "TinyGPTModel",
                .product(name: "MLX", package: "mlx-swift"),
                .product(name: "MLXNN", package: "mlx-swift"),
                .product(name: "MLXRandom", package: "mlx-swift"),
            ],
            exclude: ["README.md"]
        ),
        // `TinyGPTServe` exposes an OpenAI-compatible HTTP endpoint over a
        // loaded posttrainllm / HF model. This is the adapter that lets
        // `lm-evaluation-harness` (HellaSwag, MMLU-Pro, GSM8K, IFEval, …)
        // evaluate any posttrainllm-loaded model. Lives in its own library so the
        // executable target stays a thin CLI shim AND so we can unit-test
        // the server by calling `Serve.start()` directly from XCTest.
        // See docs/integrations/lm_eval_integration.md.
        .target(
            name: "TinyGPTServe",
            dependencies: [
                "TinyGPTIO",
                "TinyGPTModel",
                .product(name: "MLX", package: "mlx-swift"),
                .product(name: "MLXNN", package: "mlx-swift"),
                .product(name: "MLXRandom", package: "mlx-swift"),
            ]
        ),
        // MLXRun — `posttrainllm-mlxrun`, model-run's MLX-Swift-LM
        // runner as a sibling executable. Separate process AND target so
        // MLXLMCommon's `Module.numParameters()` extension can't leak
        // into the main CLI's name lookup (transitively-imported module
        // extensions apply module-wide) and collide with TinyGPTModel's
        // own `numParameters()` members.
        .executableTarget(
            name: "MLXRun",
            dependencies: [
                .product(name: "MLXLLM", package: "mlx-swift-lm"),
                .product(name: "MLXVLM", package: "mlx-swift-lm"),
                .product(name: "MLXLMCommon", package: "mlx-swift-lm"),
                .product(name: "MLXEmbedders", package: "mlx-swift-lm"),
                .product(name: "HuggingFace", package: "swift-huggingface"),
                .product(name: "Tokenizers", package: "swift-transformers"),
            ]
        ),
        .executableTarget(
            name: "TinyGPT",
            dependencies: [
                "TinyGPTIO",
                "TinyGPTModel",
                "TinyGPTBench",
                "TinyGPTServe",
                "TinyGPTData",
                "TinyGPTScreen",
                "TinyGPTCheck",
                "TinyGPTRun",
                .product(name: "MLX", package: "mlx-swift"),
                .product(name: "MLXNN", package: "mlx-swift"),
                .product(name: "MLXOptimizers", package: "mlx-swift"),
                .product(name: "MLXRandom", package: "mlx-swift"),
            ],
            swiftSettings: [
                // Workaround for an Xcode-27 Beta SIL optimizer crash. The
                // DeadArgSignatureOpt pass hits an OSSA "didn't complete
                // lifetimes" assertion (PassManager.cpp:1504) on the
                // `() -> Never` closures the Eval* commands pass for usage
                // handling (e.g. `usage: { exitUsage() }`). Without this,
                // `swift build -c release` of this executable target crashes
                // the compiler; the perf-critical library targets
                // (TinyGPTModel / TinyGPTServe) are unaffected and keep full
                // optimization. Scope is the one buggy pass, release only.
                // Remove when the toolchain bug is fixed.
                .unsafeFlags(["-Xllvm", "-sil-disable-pass=DeadArgSignatureOpt"],
                             .when(configuration: .release)),
            ]
        ),
        .executableTarget(
            name: "TinyGPTApp",
            dependencies: [
                .product(name: "SaaSMakerUI", package: "ui-library"),
                .product(name: "AppHealth", package: "app-health"),
                "TinyGPTIO",
                "TinyGPTModel",
                "TinyGPTCheck",
                .product(name: "MLX", package: "mlx-swift"),
                .product(name: "MLXNN", package: "mlx-swift"),
                .product(name: "MLXRandom", package: "mlx-swift"),
            ]
        ),
        .testTarget(name: "TinyGPTAppTests", dependencies: [
            "TinyGPTApp",
            .product(name: "AppHealth", package: "app-health"),
        ]),
        .testTarget(
            name: "TinyGPTIOTests",
            dependencies: ["TinyGPTIO"],
            resources: [.copy("Fixtures")]
        ),
        .testTarget(
            name: "TinyGPTModelTests",
            dependencies: ["TinyGPTModel"]
        ),
        // Exercises the OpenAI-compatible HTTP server by calling
        // `Serve.start()` directly (no subprocess, no curl). Same caveat as
        // TinyGPTModelTests — the MLX runtime needs the Metal library, so
        // these tests must be run via `xcodebuild test` (or Xcode UI),
        // NOT `swift test`.
        .testTarget(
            name: "TinyGPTServeTests",
            dependencies: ["TinyGPTServe", "TinyGPTModel"]
        ),
        // Runner-planning tests for model-run — pure fixtures over
        // ModelCheckReport, no network, no subprocesses.
        .testTarget(
            name: "TinyGPTRunTests",
            dependencies: ["TinyGPTRun", "TinyGPTCheck"]
        ),
        // Pure-Foundation verdict tests — fixtures only, no network, no
        // Metal. Safe under plain `swift test`.
        .testTarget(
            name: "TinyGPTCheckTests",
            dependencies: ["TinyGPTCheck", "TinyGPTIO"]
        ),
    ],
    swiftLanguageModes: [.v5]
)
