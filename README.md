# FlowTrace AI

> **Seeing is not understanding.**

**Innodata AI Hackathon — Track 2: Visual Problem & Model Evaluation**

FlowTrace AI is an automated, reproducible synthetic visual reasoning benchmark that procedurally generates industrial process connectivity diagrams, computes independently verifiable reference answers with **zero LLM involvement**, constructs layout-invariant counterfactual twins, and evaluates frontier multimodal models cleanly.

> **Engineering Scope Notice:** FlowTrace AI is a research benchmark for simplified directed connectivity reasoning—**not** a certified industrial safety control system or physical fluid/hydraulic simulator.

---

## Practical Motivation

Frontier vision-language models frequently achieve high scores on static diagram benchmarks through superficial label heuristics or linguistic priors rather than genuine visual state comprehension. In plant diagnostics and piping inspection, misreading a single closed isolation valve, stopped pump, or reversed check valve alters downstream reachability completely. FlowTrace AI measures whether models truly read **operating states, flow directions, and causal changes** rather than guessing.

## Main Research Contribution

1. **Deterministic Seeded Diagram Factory (`flowtrace.generator`, `flowtrace.renderer`)**: Synthesizes reproducible industrial schematics via SHA-256 derived seeds across **6 topology families** (`linear`, `parallel_branching`, `bypass`, `converging`, `multi_stage`, `recirculation`) and **5 structural difficulty levels** (`L1`–`L5`), using obstacle-aware orthogonal A\* routing and monochrome-safe SVG/PNG rendering (`engineering`, `monochrome`, `blueprint`).
2. **Dual Independent Deterministic Solvers (`flowtrace.reasoning`)**: Cross-checks a primary `NetworkXSolver` against an independent pure-Python `NativePythonSolver` (**zero NetworkX imports**, separate BFS/DFS/level-DAG algorithms) over **11 visual reasoning families**.
3. **Counterfactual & Appearance Twin Engine (`flowtrace.counterfactual`)**: Evaluates causal visual understanding through layout-invariant pairs spanning answer-changing semantic edits (Category A), answer-preserving semantic controls (Category B), and appearance-only visual shifts (Category C) verified by pixel-level diff masks.
4. **Mutation Validation Laboratory (`flowtrace.validation.mutation_lab`)**: Audits FlowTrace's own validators by injecting controlled faults across ground-truth, graph, rendering, twin-integrity, and solver-bug classes alongside unmodified valid controls.
5. **Isolated Evaluation & Carbon-Graphite Research Dashboard (`flowtrace.evaluation`, `flowtrace.api`, `frontend/`)**: Strictly prevents ground-truth leakage (`ModelFacingTask`), separates `LIVE` experiments from `MOCK` infrastructure runs in SQLite, and surfaces a full-stack interactive research UI with a deterministic zero-LLM Scene Playground.

---

## System Architecture

```text
Seed + YAML/Env Config (flowtrace.seed, flowtrace.config)
  └─> Procedural Topology Generator + Orthogonal A* Router (flowtrace.generator)
        └─> Programmatic SVG/PNG Renderer (flowtrace.renderer: svg + resvg-py)
              └─> Automated Scene & Render Gate (scene_validator)
                    ├─> Visual Question Factory (flowtrace.tasks: 11 families)
                    │     ├─> Primary Solver: NetworkXSolver
                    │     └─> Secondary Solver: NativePythonSolver (pure Python)
                    │           └─> Leakage-Free ModelFacingTask Export (model_tasks.jsonl)
                    ├─> Counterfactual Twin Engine (Cat A / Cat B / Cat C + diff masks)
                    │     └─> Mutation Validation Laboratory (69 fault/control checks)
                    └─> Multimodal Evaluator + SQLite Store (experiments/flowtrace.db)
                          └─> FastAPI Backend + React Research Dashboard (:8000 / :5173)
```

---

## Actual Benchmark Statistics (`bmk_29aaaa2aa774` & `twins_ffaf547f9d0c`)

| Metric | Value | Notes / Meaning |
| :--- | :---: | :--- |
| **Source Scene Dataset** | `ds_b0c206b6a40c` | `30` unique scenes (`seed=42`, mixed L1–L5, 6 topologies, `0` rejected attempts) |
| **Pre-Enumeration Ineligible Slots** | `826` | Structural slots skipped before spec build (unreachable pairs, `<2` routes, single-source upstream, redundant chains) |
| **Enumerated Eligible Candidates** | `1,558` | Compiled eligible `QuestionSpec` candidates across 30 scenes |
| **Semantic Duplicates** | `0` | Deduplicated prior to solver checks |
| **Attempted Dual-Solver & Bundle Validation** | `1,558` | All `1,558` unique candidates solved by both solvers and validated |
| **Validation / Solver Failures** | `0` | Rejected invalid or disagreeing candidates (`rejected_count = 0`) |
| **Eligible Unselected Candidates** | `1,258` | Valid solved candidates held out strictly by deterministic `300`-task balanced sampling (not failures) |
| **Accepted Benchmark Tasks** | **`300`** | Exported across 11 reasoning families; `tasks.jsonl` SHA-256 `a907bb2f...` |
| **Accepted Counterfactual Twin Pairs** | **`100`** | `50` answer-changing semantic, `20` answer-preserving controls, `30` appearance-only (`twins_ffaf547f9d0c`, from `856` candidates with `26` solver-ineligible rejections) |

---

## Actual Validation Results

- **Pre-Selection Dual-Solver Consensus**: **`1,558 / 1,558` (`100.0%`)**, `0` disagreements
- **Exported Benchmark Validation (`validate-tasks`)**: **`300 / 300` (`100.0%`)** valid, `0` invalid, `0` solver disagreements (`0.52s`)
- **Counterfactual Twin Validation (`validate-twins`)**: **`100 / 100` (`100.0%`)** valid pairs, `0` invalid, `0` solver disagreements (`7.54s` standalone / `11.21s` report)
- **Mutation Validation Laboratory (`reports/final_mutation_report.json`)**:
  - **`69`** total experiments (`57` applicable faults, `2` equivalent non-blocking graph mutations, `10` valid controls, `0` execution errors)
  - **Killed Applicable Mutations**: **`57 / 57`** (`0` survived) → **Mutation Score = `1.0000` (`100.0%`)**
  - **Valid Control False Rejections**: **`0 / 10`** (`0.0000`)

---

## Actual Model Evaluation Results

| Run ID | Kind | Provider / Model | Scope | Completion | Valid Accuracy | Outcome / Status |
| :--- | :---: | :--- | :--- | :---: | :---: | :--- |
| `exp_708d813ce451` | **`LIVE`** | `gemini` / `gemini-3.5-flash-lite` | Stage A Smoke (`n=5`, `seed=42`, image) | `5 / 5` | **`80.0%` (`4/5`)** | 4 correct (`component_counting`, `state_recognition`, `operational_reachability`, `alternative_routing`); 1 wrong (`multi_hop_path` `ft_2028a84ddcad62`: ref `5` vs `7`); mean latency `2,908.3 ms` |
| `exp_65c4ee542078` | `LIVE` | `gemini` / `gemini-2.5-flash` | Stage A Probe (`n=5`) | `0 / 5` | `Not evaluated` | HTTP `404 NOT_FOUND` (model retired for new API keys) |
| `exp_58b2a390dff0` | `LIVE` | `anthropic` / `claude-sonnet-4-20250514` | Stage A Probe (`n=5`) | `0 / 5` | `Not evaluated` | HTTP `403 PermissionDeniedError` (token lacks model access) |
| `mock_93b073dd4329` | `MOCK` | `mock` / `mock-vision-v1` | Infra check (`n=20` image+text) | `40 / 40` | `—` | Infrastructure test only (never frontier evidence) |
| `mock_775dbe689701` | `MOCK` | `mock` / `mock-twin-v1` | Infra check (`20` twin pairs) | `33 / 33` | `—` | Infrastructure test only (never frontier evidence) |

*Note: Only `n=5` live smoke evaluation is reported for `gemini-3.5-flash-lite`; larger Stage B (`20` matched image vs. text tasks) and Stage C (`15` twin pairs) evaluations require explicit authorization.*

---

## Visual Examples & Screenshots Status

Automated Chrome DOM screenshots were not captured in this environment because headless Chrome's remote debugging port (`DevToolsActivePort`) was unavailable (documented in [`submission/screenshots/README.md`](submission/screenshots/README.md)). Real generated schematic renders and counterfactual visual-diff outputs are included under [`submission/sample_outputs/`](submission/sample_outputs/):

| Sample Benchmark Schematic (`scene_000001.png`) | Counterfactual Original | Counterfactual Modified | Pixel Diff Mask |
| :---: | :---: | :---: | :---: |
| ![Benchmark Diagram](submission/sample_outputs/benchmark_scene_000001.png) | ![Twin Original](submission/sample_outputs/sample_twin_original.png) | ![Twin Modified](submission/sample_outputs/sample_twin_modified.png) | ![Twin Diff Mask](submission/sample_outputs/sample_twin_diff_mask.png) |

---

## Quick Start

### Option 1: Docker Compose (Recommended Full-Stack Single Command)

No local Python, Node.js, or external AI API keys required to launch the production dashboard and explore datasets, twins, mutation testing, and the deterministic playground:

```bash
docker compose up --build
# Open http://127.0.0.1:8000/
```

*(Note: Verify `docker info` succeeds locally; Docker build/up uses a multi-stage Node 22 Alpine + Python 3.12.11 Slim image running as non-root `flowtrace` on port `8000` with `/api/health` checks.)*

### Option 2: Native Development Environment

```bash
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

python -m pip install -e ".[dev]"
python -m flowtrace doctor
```

Run backend + Vite frontend dev server:

```bash
# Terminal 1 — FastAPI Backend
python -m uvicorn flowtrace.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 — React Dashboard (proxies /api -> :8000)
cd frontend
npm ci
npm run dev
# Open http://127.0.0.1:5173/
```

Or serve the production React build directly from FastAPI on `:8000`:

```bash
cd frontend && npm ci && npm run build && cd ..
python -m uvicorn flowtrace.api.app:app --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000/
```

---

## One-Command Benchmark Reproduction (Offline, Zero API Keys)

```bash
# Quick Judge Demonstration (~5–10s: 12 scenes, 60 tasks, 20 twins, mutation-test, mock reports)
python -m flowtrace reproduce --profile quick --seed 42 --output artifacts/repro_quick --overwrite

# Full Submitted Benchmark Scale (30 scenes + contact sheet, 300 tasks, 100 twins, mutation-test, mock reports)
python -m flowtrace reproduce --profile full --seed 42 --output artifacts/repro_full --overwrite
```

Step-by-step verification against the submitted datasets:

```bash
python -m flowtrace validate-tasks --dataset datasets/phase03_benchmark
python -m flowtrace validate-twins --dataset datasets/phase04_twins
python -m flowtrace mutation-test --dataset datasets/phase04_twins --output reports/final_mutation_report.json
python -m pytest -q
python -m ruff check .
```

---

## Model Evaluation & API Configuration

1. Copy `.env.example` to `.env` (`.env` is ignored by both `.gitignore` and `.dockerignore`) and configure only keys you intend to use:
   - `GEMINI_API_KEY` (Google GenAI SDK)
   - `ANTHROPIC_API_KEY` (Anthropic SDK, optional)
   - `OPENAI_API_KEY` (OpenAI SDK, optional)
2. Always preview exact request budgets with `--dry-run` before invoking paid APIs:

```bash
python -m flowtrace providers
# Dry-run Stage B ablation (20 matched image + question-only tasks = 40 planned calls)
python -m flowtrace evaluate --dataset datasets/phase03_benchmark --provider gemini --model gemini-3.5-flash-lite --count 20 --mode both --seed 42 --max-requests 40 --dry-run
# Dry-run Stage C counterfactual twin run (15 pairs = 27 deduplicated calls)
python -m flowtrace evaluate-twins --dataset datasets/phase04_twins --provider gemini --model gemini-3.5-flash-lite --pairs 15 --seed 42 --max-requests 30 --dry-run
```

Export portable JSON/CSV/Markdown analytics from SQLite:

```bash
python -m flowtrace experiments
python -m flowtrace report --experiment exp_708d813ce451 --output reports/stage_a_gemini_live
```

---

## Repository Structure

```text
FlowTrace-AI/
├── configs/                # Default YAML configuration (configs/default.yaml)
├── datasets/               # Validated Phase 02–04 scenes, tasks, and twin datasets
├── docs/                   # Architecture, Methodology, Validation, and Build Log
├── experiments/            # SQLite provenance database (experiments/flowtrace.db)
├── frontend/               # React 19 + TypeScript + Vite + Tailwind research UI
├── reports/                # Mutation test JSONs and exported experiment reports
├── src/flowtrace/          # Core typed Python package (generator, renderer, reasoning, tasks, counterfactual, validation, evaluation, api, cli)
├── submission/             # Packaged hackathon submission summaries, checklists, and sample outputs
├── tests/                  # Unit & integration test suite (94 tests)
├── Dockerfile              # Multi-stage production container (Node 22 + Python 3.12.11 non-root)
├── docker-compose.yml      # Single-command compose setup on port 8000
├── requirements-prod.txt   # Pinned production Python dependencies
├── pyproject.toml          # Project metadata, dependencies, Ruff & Pytest config
├── .env.example            # Template environment configuration (placeholders only)
└── LICENSE                 # MIT License
```

---

## Known Limitations

- Simplified directed connectivity reasoning only (no fluid mechanics, head loss, cavitation, or certified industrial P&ID verification).
- Structural difficulty `L1`–`L5` and complexity proxies are deterministic graph metrics, not calibrated human cognitive difficulties.
- Live frontier evaluation is currently limited to the `n=5` Gemini Stage A smoke test (`exp_708d813ce451`); full Stage B/C runs await explicit API budget approval.
- Cross-platform PNG antialiasing differs slightly between Windows host fonts and Linux `fonts-dejavu-core`, while scene graphs, SVG geometry, and solver reference answers remain strictly bit-deterministic.

See [`submission/KNOWN_LIMITATIONS.md`](submission/KNOWN_LIMITATIONS.md) for the complete analysis.

---

## License & Attribution

Licensed under the [MIT License](LICENSE). Built using open-source libraries including FastAPI, Pydantic, NetworkX, NumPy, Pillow, `resvg-py`, Typer, Uvicorn, Google GenAI SDK, Anthropic SDK, OpenAI SDK, React, Vite, Tailwind CSS, Recharts, and Lucide.
