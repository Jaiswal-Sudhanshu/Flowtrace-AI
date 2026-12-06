# FlowTrace AI — System Architecture

> **Seeing is not understanding.**

## 1. Pipeline Overview

FlowTrace AI is designed as a deterministic, end-to-end visual task factory and model evaluation pipeline:

```text
Configuration + Seed
  → Procedural Industrial System Generator   [Phase 02 ✓]
  → Structured Scene Graph (SceneGraph)      [Phase 01 ✓]
  → Synthetic Diagram Renderer (SVG / PNG)   [Phase 02 ✓]
  → Automated Scene Validation Engine        [Phase 02 ✓]
  → Visual Question Generator                [Phase 03 ✓]
  → Deterministic Reference Solver (Primary) [Phase 03 ✓]
  → Independent Reference Solver (Secondary) [Phase 03 ✓]
  → Task Validation & Audit Export           [Phase 03 ✓]
  → Counterfactual Twin Engine               [Phase 04 ✓]
  → Mutation Validation Lab & Pair Metrics   [Phase 05 ✓]
  → Provider-Independent Model Evaluation    [Phase 06 ✓]
  → Research Analytics & Report Exports      [Phase 06 ✓]
  → Interactive React + Vite Dashboard       [Phase 07 ✓]
  → Production Docker, Audit & Reproduction  [Phase 08 ✓]
```

## 2. Implemented Modules (Phase 01–08)

| Module | Path | Responsibility |
| :--- | :--- | :--- |
| Package Root | `src/flowtrace/__init__.py` | Package version metadata (`0.1.0`). |
| Seed Engine | `src/flowtrace/seed.py` | SHA-256 deterministic seed derivation (`derive_seed`, `SeedContext`) producing isolated `random.Random` and `numpy.random.Generator` instances without mutating global RNG state. |
| Configuration | `src/flowtrace/config.py` | Pydantic-validated YAML + `FLOWTRACE_*` environment override loading, strict `extra="forbid"` rejection, and secret-safe inspection (`to_safe_dict`, `get_provider_credential_status`). |
| Schemas | `src/flowtrace/schemas/` | Typed `SceneGraph`, `BenchmarkTask`, `ModelFacingTask`, `QuestionSpec`, `SolverResult`, `BenchmarkTaskRecord`, `CounterfactualPairRecord`, `TwinDatasetManifest`, `MutationReport`, and `compare_answers()`. |
| Procedural Generator & Router | `src/flowtrace/generator/` | Constructive topology generators for 6 families (`linear`, `parallel_branching`, `bypass`, `converging`, `multi_stage`, `recirculation`), 5 difficulty profiles, grid placement, and obstacle-aware orthogonal A\* routing. |
| SVG & PNG Renderer | `src/flowtrace/renderer/` | Programmatic SVG schematic synthesis with monochrome-safe symbols, `RenderStyleOptions` (`pipe_stroke_width`, `font_size`, `grid_opacity`), 3 themes (`engineering`, `monochrome`, `blueprint`), compact legend, crossing hops, and `resvg-py` PNG rasterization. |
| Dual Reasoning Solvers | `src/flowtrace/reasoning/` | Primary `NetworkXSolver` and independent pure-Python `NativePythonSolver` (zero NetworkX imports) answering all 11 question families. |
| Visual Question Factory | `src/flowtrace/tasks/` | Eligible `QuestionSpec` generation, deterministic wording templates, structural complexity proxies, semantic deduplication, balanced sampling, and portable JSONL dataset export. |
| Counterfactual Twin Engine | `src/flowtrace/counterfactual/` | Semantic/appearance intervention operators, canonical semantic & layout-invariance verifier, Pillow/NumPy visual diff + mask generator, balanced twin generator, and HTML/Markdown audit gallery builder. |
| Pure Evaluation & Analytics | `src/flowtrace/evaluation/` | Prompt builder (`prompt.py`), strict parser (`parser.py`), official SDK adapters & `MockProvider` (`providers.py`), stratified sampler (`sampler.py`), SQLite store (`store.py`), failure classifier (`failures.py`), clustered bootstrap analytics (`analytics.py`), counterfactual metrics (`metrics.py`), budget-aware runner (`runner.py`), and CSV/JSON/MD reporter (`reports.py`). |
| Validation & Mutation Lab | `src/flowtrace/validation/` | Scene/SVG/PNG validation, dual-solver task validation, independent counterfactual twin validation (`validate_twin_pair`), and `run_mutation_laboratory` (5 fault categories + equivalent + valid controls). |
| CLI | `src/flowtrace/cli.py` | Typer CLI implementing `version`, `doctor`, `config`, `generate-scenes`, `generate-tasks`, `validate-tasks`, `inspect-task`, `dataset-stats`, `generate-twins`, `validate-twins`, `mutation-test`, `twin-stats`, `inspect-pair`, `providers`, `evaluate`, `evaluate-twins`, `experiments`, `report`, `resume`, and `reproduce`. |
| Backend API | `src/flowtrace/api/app.py`, `dashboard_service.py` | Read-only FastAPI app + deterministic Scene Playground (`/health`, `/api/health`, `/api/overview`, `/api/datasets/*`, `/api/experiments/*`, `/api/reports/*`, `/api/twins/*`, `/api/validation/mutation*`, `/api/playground/*`) and static production `frontend/dist` serving. |
| Frontend UI | `frontend/` | React 19 + TypeScript + Vite + Tailwind CSS + Recharts research dashboard in carbon-graphite (`#0A0A0B`) + muted periwinkle (`#818CF8`) styling. |

## 3. Simplified Industrial Connectivity Semantics

FlowTrace explicitly models **simplified directed reachability**, not physical pressure, flow rate, or hydraulic simulation:

1. **Component types & permitted states**:
   - `source_tank`: `active` (permits flow), `empty`, `isolated`
   - `destination_tank`: `active` (permits flow), `full`, `isolated`
   - `pump`: `on` (permits flow), `off`, `fault`
   - `valve`: `open` (permits flow), `closed`, `fault`
   - `check_valve`: `active` (permits forward-only flow), `blocked`
   - `junction`: `active` (permits flow), `blocked`
   - `filter`: `active` (permits flow), `blocked`
2. **Connection semantics**:
   - Edges are directed (`source_id -> target_id`) with distinct `role` (`pipeline` or `bypass`) and `state` (`open` or `blocked`).
   - A connection permits flow iff `connection.state == "open"`, `source.permits_flow()`, and `target.permits_flow()`.
   - Self-loops, duplicate IDs, and dangling endpoints are rejected at schema validation time.

## 4. Information Isolation Boundary

Evaluated multimodal models receive **only** `ModelFacingTask`:
- `task_id`
- `image_path`
- `question`
- `answer_type`
- `response_format_instructions`

`reference_answer`, `scene_id`, `seed`, `pair_id`, `pair_category`, `intervention_operator`, `validation_status`, and `generation_metadata` are strictly excluded from the model-facing contract. Both items in a counterfactual pair share completely opaque identifiers (`ft_<hex>`, `images/img_<hex>.png`) in `model_tasks.jsonl`.

## 5. Production Deployment & Scope Boundaries

- **Containerization**: Multi-stage `Dockerfile` (Node 22 Alpine frontend build -> Python 3.12.11 Slim runtime running as non-root `flowtrace`) + `docker-compose.yml` exposing the full-stack UI & API on port `8000` with zero external API keys required for offline browsing or deterministic simulation.
- **Submission Evidence**: `submission/` packages checksummed benchmark statistics, validation summaries, evaluation summaries, limitations, and reproducible CLI/Docker runbooks.
