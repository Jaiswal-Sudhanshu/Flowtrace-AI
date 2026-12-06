# FlowTrace AI — Submission Evidence Index

Every artifact listed below lives in the repository and contains zero API credentials, `.env` files, or unverified mock substitutions.

## 1. Core Submission Documents (`submission/`)
| Artifact | Description |
| :--- | :--- |
| [`FINAL_FACTS.json`](FINAL_FACTS.json) | Single source of truth for all verified counts, checksums, solver consensus, mutation score, test runs, and live model results. |
| [`TECHNICAL_REPORT.md`](TECHNICAL_REPORT.md) | Full 15-section technical report covering architecture, solvers, counterfactuals, validation, evaluation, and limitations. |
| [`PRESENTATION_CONTENT.md`](PRESENTATION_CONTENT.md) | 10-slide hackathon pitch deck grounded in verified figures and real schematic visuals. |
| [`DEMO_SCRIPT.md`](DEMO_SCRIPT.md) | 3-minute walkthrough narration synced to live dashboard workflows. |
| [`PROJECT_DESCRIPTION.md`](PROJECT_DESCRIPTION.md) | Concise title, pitch, ~100w summary, ~250w technical overview, and `[MANUAL]` link placeholders for the submission portal. |
| [`SUBMISSION_CHECKLIST.md`](SUBMISSION_CHECKLIST.md) | Honest status checklist separating verified artifacts from incomplete/blocked manual items. |
| [`REPRODUCTION_GUIDE.md`](REPRODUCTION_GUIDE.md) | Exact quick offline, full-scale, Docker, native, and evaluation CLI commands. |
| [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md) | Complete disclosure of connectivity vs. hydraulic boundaries, small live `n=5` sample, API blockers, and host Docker/Chrome blockers. |
| [`BENCHMARK_STATISTICS.json`](BENCHMARK_STATISTICS.json) | Structured summary extracted from `phase02_demo`, `phase03_benchmark`, and `phase04_twins`. |
| [`VALIDATION_SUMMARY.json`](VALIDATION_SUMMARY.json) | Structured validation + mutation summary (`300/300`, `100/100`, `57/57`). |
| [`MODEL_EVALUATION_SUMMARY.json`](MODEL_EVALUATION_SUMMARY.json) | Complete persisted evaluation digest strictly separating `LIVE`, blocked probes, and `MOCK` checks. |

## 2. Representative Sample Outputs (`submission/sample_outputs/`)
| File | Contents / Purpose |
| :--- | :--- |
| `benchmark_scene_000001.png`, `benchmark_scene_000006.png` | Representative Phase 03 benchmark schematics (`engineering` theme). |
| `phase02_contact_sheet.png` | Multi-scene gallery across topology families and difficulty levels L1–L5. |
| `theme_monochrome_sample.png`, `theme_blueprint_sample.png` | Visual theme variations demonstrating monochrome legibility and non-semantic styling. |
| `sample_internal_task.json` vs `sample_model_facing_task.json` | Side-by-side comparison proving `model_tasks.jsonl` strips `scene_id`, `reference_answer`, and solver metadata. |
| `task_multi_hop_path_sample.json`, `task_critical_component_sample.json`, `task_unique_shortest_path_sample.json` | Representative tasks with full complexity proxies and matching `networkx_primary` + `native_python_secondary` solver outputs. |
| `twin_answer_changing_semantic_{orig,mod,mask}.png` + `_record.json` | Category A pair `ftp_60f13e6703884b`: closing bypass valve `V02` shifts `multi_hop_path` from `5` to `"UNREACHABLE"`. |
| `twin_answer_preserving_semantic_{orig,mod,mask}.png` + `_record.json` | Category B control `ftp_81e49cdaa7131e`: closing `V03` preserves `physical_reachability` (`["T04", "T05", "T06"]`). |
| `twin_appearance_only_{orig,mod}.png` + `_record.json` | Category C pair `ftp_84615b8b77f804`: `font_scale` variation (`10.5` → `11.6`) preserves `multi_hop_path = 5`. |
| `phase02_demo_manifest.json`, `phase03_benchmark_manifest.json`, `phase03_generation_report.json`, `phase04_twins_manifest.json`, `phase04_generation_report.json`, `default_config.yaml` | Portable dataset manifests, SHA-256 checksums, generation reports, and default non-secret configuration. |

## 3. Validation Artifacts (`submission/validation/`)
- [`benchmark_validation_report.json`](validation/benchmark_validation_report.json): `300 / 300` valid tasks, `0` solver disagreements.
- [`twin_validation_report.json`](validation/twin_validation_report.json): `100 / 100` valid counterfactual pairs, `0` solver disagreements.
- [`final_mutation_report.json`](validation/final_mutation_report.json): `69` mutation experiments, `57 / 57` killed applicable faults (`1.0000`), `2` equivalent, `0 / 10` control false rejections.

## 4. Experiment Records (`submission/experiments/`)
- [`gemini_stage_a_experiment_summary.json`](experiments/gemini_stage_a_experiment_summary.json), [`gemini_stage_a_task_results.csv`](experiments/gemini_stage_a_task_results.csv), [`gemini_stage_a_failure_cases.json`](experiments/gemini_stage_a_failure_cases.json), [`gemini_stage_a_research_report.md`](experiments/gemini_stage_a_research_report.md): Live `gemini-3.5-flash-lite` Stage A smoke evaluation (`5/5` completed, `4/5` = `80.0%`).
- [`anthropic_stage_a_blocked_probe_summary.json`](experiments/anthropic_stage_a_blocked_probe_summary.json): Blocked Anthropic probe (`0/5`, HTTP `403 PermissionDeniedError`).
- [`mock_benchmark_infra_summary.json`](experiments/mock_benchmark_infra_summary.json) & [`mock_twin_infra_summary.json`](experiments/mock_twin_infra_summary.json): `MOCK` pipeline verification artifacts (never frontier evidence).

## 5. Screenshots Status (`submission/screenshots/`)
- [`screenshots/README.md`](screenshots/README.md): Documents why automated headless Chrome DOM screenshot capture did not run (`DevToolsActivePort` unavailable locally) and points to verified HTTP UI responses and rendered schematic assets.
