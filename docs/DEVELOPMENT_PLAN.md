# FlowTrace AI — Development Plan

## Phase 01: Foundation (Current — Complete)
- Repository structure, `AGENTS.md`, `pyproject.toml`, virtual environment.
- Deterministic `SeedContext` and `derive_seed`.
- Pydantic configuration loader (`configs/default.yaml` + `FLOWTRACE_*` overrides).
- Core `SceneGraph`, `Component`, `Connection`, `BenchmarkTask`, and `ModelFacingTask` schemas.
- Typer CLI (`version`, `doctor`, `config`) and FastAPI `/health` endpoint.
- Unit & integration tests, Ruff linting, Dockerfile, Docker Compose, and GitHub Actions CI.

## Phase 02: Procedural Industrial System Generator (`flowtrace.generator`)
- Seeded DAG/topology synthesis with source tanks, destination tanks, pumps, valves, check valves, junctions, and bypass routes.
- Grid/orthogonal layout solver producing collision-free `Point2D` coordinates and routing geometry.
- Difficulty tiers (`easy`, `medium`, `hard`) controlling graph depth, branching factor, and bypass complexity.

## Phase 03: Synthetic Diagram Renderer (`flowtrace.renderer`)
- Deterministic SVG vector rendering + Pillow/Cairo PNG rasterization.
- Distinct industrial glyphs for component types and operating states (`open` vs `closed`, `on` vs `off`, directional check-valve arrows).
- Visual style presets for appearance robustness interventions.

## Phase 04: Deterministic Reasoning & Question Engine (`flowtrace.reasoning`, `flowtrace.tasks`)
- Primary NetworkX flow solver + secondary independent matrix/BFS solver.
- Question templates across all 7 task families with uniqueness and answerability guarantees.

## Phase 05: Counterfactual Twin & Validation Engine (`flowtrace.counterfactual`, `flowtrace.validation`)
- Paired semantic and appearance interventions sharing identical layout geometry.
- Automated rejection pipeline + mutation test suite.
- Reproducible dataset packaging (`datasets/`).

## Phase 06: Model Evaluation & Provenance (`flowtrace.evaluation`)
- Provider-independent multimodal evaluator interface.
- Mock provider (testing only) plus optional Gemini, OpenAI, and Anthropic adapters.
- Image-enabled vs. question-only ablation, latency, token/cost, and counterfactual pair metrics stored in SQLite.

## Phase 07: Analytics & Interactive Dashboard (`flowtrace.analytics`, `frontend/`)
- FastAPI dataset & experiment endpoints.
- React + TypeScript + Vite + Tailwind + Recharts dashboard for inspecting pairs, failure modes, and accuracy breakdowns.
