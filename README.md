# FactoryVision AI

[![Source verification](https://github.com/GiannisPap24/factoryvision-ai/actions/workflows/verify.yml/badge.svg?branch=main)](https://github.com/GiannisPap24/factoryvision-ai/actions/workflows/verify.yml)
[![Python 3.14.10](https://img.shields.io/badge/Python-3.14.10-blue)](docs/local-demo.md)
[![MIT licence](https://img.shields.io/badge/License-MIT-teal)](LICENSE)

**A local visual anomaly inspection research app built with PyTorch and Streamlit.**
Explore six registered research methods; real inference requires verified local artifacts.
Try the interface and synthetic workflow after installation—no dataset or model weights needed.

[Quick start](#quick-start-clone-to-first-demo) · [Available workflows](#what-you-can-run) · [Research results](#research-results-and-limits) · [Documentation](docs/README.md)

![FactoryVision Overview: Open synthetic demo is the first action, six methods are registered and zero Cashew models are ready](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/overview.jpg)
*Start with original synthetic examples. Registered methods remain unavailable until their exact local artifacts are verified.*

**Research demonstration. Not validated for industrial acceptance, food safety or automated product-quality decisions.**

### Explore the interface

These reviewed captures show the previous V2 interface. See the [V3 workbench guide](docs/interface.md) for the current navigation and preview controls.

| Synthetic Demo | Model Catalog |
|---|---|
| [![Original rectangle and circle, two valid inputs, one rejected input and empty prediction fields](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/demo.jpg)](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/demo.jpg) | [![Cashew method cards showing Unavailable, method descriptions and model-card downloads](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/catalog.jpg)](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/catalog.jpg) |
| Generated geometry exercises validation; no model inference or defect decision occurs. | Browse registered methods and their limitations without downloading weights. |
| **Synthetic Human Review** | **Synthetic results and exports** |
| [![Saved synthetic observation marked needs further review, with one reviewed example, one pending example and review export buttons](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/human-review.jpg)](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/human-review.jpg) | [![Validation results with null scores and thresholds, synthetic CSV and JSON download buttons and the review privacy notice](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/exports.jpg)](https://raw.githubusercontent.com/GiannisPap24/factoryvision-ai/main/docs/images/exports.jpg) |
| Notes and revisions are session-only. Export them before navigation clears them. Human observations are not ground truth. | Download the real demonstration outputs. Synthetic exports cannot become research reports. |

## What it does

- [Synthetic robustness diagnostics](docs/protocols/robustness-source-only.md): deterministic perturbations, scalar stability reports and a bounded Windows analytical worker. No actual model execution or validated OOD detector is provided by this workflow.
- Model Registry V1: artifact versions, provenance and eight historical evidence summaries, available without weights. [Scope and verification](docs/milestone-5b-model-registry.md).
- Eight workspaces: Overview, Inspect, Compare, Batch Inspection, Reports, Model Catalog, Research and Demo.
- Six registered methods: four Cashew methods (autoencoder, spatial baseline, ResNet18 feature memory and student–teacher) and two experimental MetalParts methods.
- With verified local artifacts: explicit CPU inference, aligned heatmaps, overlays, reconstructions where supported, model-specific scores and latency.
- Batch inspection of up to 20 images, with validation, retained error rows and deterministic CSV/JSON research reports.
- [Human Review V1](docs/milestone-5a-human-review.md): session-local observations on individual results, revision history and explicit JSON/CSV exports. Predictions remain unchanged; feedback is not verified ground truth.

## What you can run

| Available after a fresh installation | Requires verified local research artifacts |
|---|---|
| Overview and historical Research summaries | Real single-image inspection |
| Model Catalog and downloadable model cards | Multi-model comparison and anomaly maps |
| Synthetic Demo and its CSV/JSON examples | Batch inference and completed research reports |
| Synthetic human-review practice, with null prediction fields | Human review of actual single-image and batch results |

The separate [robustness Python examples](docs/protocols/robustness-source-only.md)
also run without weights. They generate their own synthetic pixels; real-development
admission and model execution remain disabled.

The public repository contains **no datasets, checkpoints or pretrained weights**. Unavailable models remain disabled; there are no fabricated predictions or automatic weight downloads. See [artifact prerequisites](docs/reproduction.md).

## Quick start: clone to first demo

Verified platform: **Windows AMD64 · Python 3.14.10 · uv 0.13.5**. Git and an internet connection are needed for the initial checkout and dependencies.

1. In PowerShell, choose a working folder and clone the public repository:

   ```powershell
   git clone https://github.com/GiannisPap24/factoryvision-ai.git
   if ($LASTEXITCODE -ne 0) { throw 'Clone failed' }
   Set-Location factoryvision-ai
   ```

2. Follow [download and verify local tools](docs/local-demo.md#download-and-verify-local-tools) once to prepare project-local Python and uv. Start at that section if you have already cloned; do not repeat the clone. The guide includes exact download URLs, SHA-256 checks and the Python signature check. Then install from the repository root:

   ```powershell
   $env:UV_PROJECT_ENVIRONMENT = Join-Path (Get-Location) '.venv-31410'
   $env:UV_CACHE_DIR = Join-Path (Get-Location) '.uv-cache'
   $env:UV_PYTHON_DOWNLOADS = 'never'
   .tools/uv-0.13.5/uv.exe sync --locked --extra app --python .tools/python-3.14.10/python.exe
   if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
   ```

3. Start the app:

   ```powershell
   .venv-31410/Scripts/python.exe -m factoryvision.app
   ```

   Open **http://127.0.0.1:8501**, choose **Open synthetic demo → Generate synthetic demo** (or **Demo** in the header), then download the synthetic CSV or JSON. Stop the server with **Ctrl+C**. For later sessions, repeat only this launch command from the repository root.

If a model is unavailable, that is expected in a fresh checkout. There is currently no public weight bundle. See [missing-model guidance](docs/local-demo.md#missing-or-damaged-model-files) and [troubleshooting](docs/local-demo.md#troubleshooting) before changing local settings.

## Architecture and local privacy

The [offline input check](docs/local-demo.md#check-input-brightness-offline)
measures the brightness range of an accepted image without loading model weights.

On Windows, open **Demo → [Capture diagnostics](docs/model-catalog-demo.md#capture-diagnostics)** to compare brightness and edge contrast on five generated patterns. **Run checks** saves scalar results in a 64-slot log. First use creates two workspace folders and a 32-byte [integrity record in your Windows profile](docs/protocols/local-probe-api-v1.md#continuity-after-restart). Keep all three locations intact. You can cancel or refresh without resubmitting. No camera or model is required.

The optional [synthetic API self-check](docs/protocols/local-probe-api-v1.md) exercises local request handling, cancellation support and restart accounting with built-in patterns. It runs separately from Streamlit. The workbench does not expose a model API.

One Streamlit frontend calls reusable inference services. Immutable registries verify artifact size, SHA-256 and provenance before CPU loading with `weights_only=True`. The launcher binds to localhost, disables usage telemetry and retains CORS/XSRF protection. Use one trusted local session; do not expose it publicly.

Full uploads stay in process memory. Clear them when finished. Only upload permitted images. Input limits, session lifecycle and the limits of protected-test detection are documented in [architecture](docs/architecture.md), [inference](docs/inference.md) and [reporting](docs/reporting.md).

**[Visual memory](docs/interface.md#visual-memory-5g1)** is optional. Choose a reviewed region and confirm local retention explicitly. The crop expires after 30 days. The relative map and review snapshot last 90 days or 180 days from a confirmed reference action. Manage cases in Reports. Read the [local storage precautions](SECURITY.md) before saving.

Use **[Find earlier maps](docs/interface.md#visual-retrieval-5g2)** in Reports for selected earlier cases with independently checked positioning. Try **[Generated maps](docs/model-catalog-demo.md#generated-map-retrieval)** in Demo without weights or saved cases. Overlap describes the maps only.

In Inspect, [compare a current map](docs/interface.md#current-map-in-inspect-5g3)
without saving it. In Reports, [filter the library](docs/interface.md#case-library-5g4),
[vary hypothetical rates](docs/reporting.md#rate-ranges-5i) or
[check review capacity](docs/reporting.md#review-capacity-5i). Demo shows
[retrieval failures](docs/retrieval-evaluation.md) and
[regional intensity](docs/reporting.md#regional-intensity-5h) on generated inputs.

Editable human reviews and notes stay in the current session. Save a decision explicitly, then download its JSON/CSV if needed. Exports include all saved revisions and notes, so enter no private information. Changing inputs, models or categories clears associated session reviews. Workspace navigation also clears current work, except a completed batch and its saved reviews between Batch Inspection and Reports. A notice in the header explains which work will be cleared. Use **Lock navigation** while reviewing, then export saved reviews before leaving. Overview keeps daily counters in memory. Reviews are never sent to a cloud service or used for automatic training. [Review lifecycle and privacy limits](docs/milestone-5a-human-review.md).

**[Local inspection history](docs/interface.md#local-inspection-history-5l)** starts off. Open **Overview → Inspection history** to browse the current workspace. Select **Enable saving this session** to keep future scores, method identities, counts and timings in local SQLite. Images, filenames and notes stay out of history. Use Reports to filter by run ID, date or processing outcome, export selected readings as CSV or JSON and delete saved records. Records have no automatic expiry.

## Tests and CI

The historical [5C public main CI run](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/40795664976), at merge commit `4c3987e669360e36930ffe8d4317dd040bc0f47c` for [PR #3](https://github.com/GiannisPap24/factoryvision-ai/pull/3), passed **1,448 tests with 97.61% combined statement and branch coverage**, plus Windows packaging/privacy checks and fresh-install smoke. This evidence applies only to that historical baseline. The badge links to current main status. Coverage combines statements and branch outcomes; it is not branch-only coverage. See [coverage interpretation](docs/ci.md#interpreting-coverage).

The integrated main baseline `5d28861c9a2ed3c67e3e976b0b2935ab16926ed2`
(tree `1d91bc1fec581693faabad6202d68c07867a804d`) passed
[main CI run 42331567116](https://github.com/GiannisPap24/factoryvision-ai/actions/runs/42331567116):
**1,803 passed, 13 skipped; 96.84001981% combined coverage**. Packaging, privacy and
fresh installation passed. The skips are optional isolated-ONNX cases, not completed
real-model validation. These results belong to that exact source, not future changes.

After the installation above (including development dependencies), run:

```powershell
.venv-31410/Scripts/python.exe scripts/ci_check.py --uv .tools/uv-0.13.5/uv.exe
```

Default tests use fabricated data and require no private assets. Older counts in the [5A verification record](docs/milestone-5a-human-review.md) describe historical acceptance stages. **5C synthetic robustness and 5D CPU/display/optional synthetic ONNX tooling are integrated.**
The display allocation reduction is verified; a general latency improvement is not
established. Historical random-weight ONNX/DirectML feasibility is not trained-model
parity or production GPU readiness; production DirectML integration remains deferred.
The Industrial Precision UI and native in-page viewer are integrated. Current-viewer
NVDA speech, genuine Chrome 200% zoom and physical touch remain unverified; four eager
image encodings per viewer remain documented. Research-stage integration does not
claim WCAG certification or industrial readiness. See the [current status and gates](docs/roadmap.md),
[CI evidence](docs/ci.md) and [dataset eligibility dossier](docs/reproduction.md#dataset-eligibility-dossier).

## Research results and limits

| Scope | Evidence and limitation |
|---|---|
| Cashew | Historical autoencoder image AUROC **0.93760**, recall **0.52** at the frozen threshold; **48/100 anomalies missed**. The official test set has since been observed. |
| Feature memory / student–teacher | Development diagnostics do not establish comparable independent defect accuracy. |
| MetalParts | **Exploratory source-domain comparison**, not independent test performance; no validated binary threshold. |
| PCB1 | **BLOCKED** by cross-partition source overlap. |
| PCB2 | **INCONCLUSIVE**; 56 similarity pairs await independent human adjudication. |
| RobustAD target domain | Evaluation **NOT CLEARED**; training/test independence remains unresolved. |

Scores have different units across methods and are not defect probabilities. Heatmaps use separate relative scales. A low score does not establish defect absence; category selection is manual and wrong-category inputs are not reliably detected. Read the [Cashew model card](docs/model-card.md), [MetalParts comparison](docs/milestone-3f-metalparts-feature-memory.md) and [reproduction guide](docs/reproduction.md) before interpreting results.

## Documentation and licence

Start with the [documentation index](docs/README.md) for user guides, engineering references and historical research records.

[Setup and workflows](docs/local-demo.md) · [Architecture](docs/architecture.md) · [Development](docs/development.md) · [Roadmap](docs/roadmap.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

FactoryVision-owned source and original synthetic content: [MIT](LICENSE), Copyright (c) 2026 GiannisPap24. VisA (Zou et al., 2022), AmazonScience RobustAD, pretrained weights and dependencies retain separate terms and attribution. No third-party dataset images or weights are redistributed. See the [licensing inventory](docs/licensing.md). Screenshots show only the public interface and original geometry; these repository presentation assets are excluded from wheel and sdist packages.
