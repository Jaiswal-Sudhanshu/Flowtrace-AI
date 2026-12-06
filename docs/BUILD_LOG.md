# FlowTrace AI — Build Log

## Phase 01 — Foundation (Completed: 2026-12-05)

### 1. Environment Inspection
- **OS**: Windows
- **Python**: `3.14.5` (virtual environment at `.venv\Scripts\python.exe`)
- **Git**: `git version 2.45.1.windows.1` (initialized local repository in `D:\FlowTrace-AI`)
- **Node.js**: `v24.16.0` (available for future frontend phase)
- **Docker CLI**: `Docker version 29.6.2, build dfc4efb`
- **Docker Daemon**: Unavailable during session (Docker Desktop Linux engine pipe not running; image build/container run could not be executed in this environment)
- **Existing Workspace Directory**: `.agent/` preserved untouched

### 2. Files Created
- Root & Config:
  - `AGENTS.md`
  - `README.md`
  - `pyproject.toml`
  - `.gitignore`
  - `.env.example`
  - `configs/default.yaml`
  - `Dockerfile`
  - `docker-compose.yml`
  - `.github/workflows/ci.yml`
- Source (`src/flowtrace/`):
  - `src/flowtrace/__init__.py`
  - `src/flowtrace/__main__.py`
  - `src/flowtrace/seed.py`
  - `src/flowtrace/config.py`
  - `src/flowtrace/cli.py`
  - `src/flowtrace/schemas/__init__.py`
  - `src/flowtrace/schemas/scene.py`
  - `src/flowtrace/schemas/task.py`
  - `src/flowtrace/api/__init__.py`
  - `src/flowtrace/api/app.py`
- Tests (`tests/`):
  - `tests/unit/test_scene_schema.py`
  - `tests/unit/test_task_schema.py`
  - `tests/unit/test_seed.py`
  - `tests/unit/test_config.py`
  - `tests/integration/test_cli_and_api.py`
- Documentation (`docs/`):
  - `docs/ARCHITECTURE.md`
  - `docs/METHODOLOGY.md`
  - `docs/VALIDATION.md`
  - `docs/DEVELOPMENT_PLAN.md`
  - `docs/BUILD_LOG.md`

### 3. Key Architecture Decisions
1. **Isolated Deterministic Seeding (`flowtrace.seed`)**: Implemented SHA-256 namespace-derived seeds (`derive_seed`, `SeedContext`) creating isolated `random.Random` and `numpy.random.Generator` instances without mutating global RNG state.
2. **Strict Schema Boundaries (`flowtrace.schemas`)**:
   - `SceneGraph` enforces unique component/connection IDs, valid endpoints, non-self-loops, `ALLOWED_STATES_BY_COMPONENT`, and `extra="forbid"`.
   - `BenchmarkTask` enforces strict `AnswerType`-to-`reference_answer` matching (including separating `bool` from `int`) and projects to `ModelFacingTask`, which excludes `reference_answer`, `scene_id`, `seed`, `intervention`, and `generation_metadata`.
3. **Cross-Version Python Compatibility**: Local `.venv` runs Python 3.14.5 (`networkx 3.7`, `numpy 2.5.5`), while `Dockerfile` and CI target Python 3.11+. `pyproject.toml` uses compatible range constraints (`requires-python = ">=3.11"`) so Python 3.11 and 3.14 both resolve compatible wheels cleanly.
4. **Honest Phase 01 Scope**: Deferred Phase 02+ packages (`generator`, `renderer`, `reasoning`, `tasks`, `counterfactual`, `validation`, `evaluation`, `analytics`, `frontend`) and runtime directories (`datasets`, `experiments`, `reports`, `scripts`) rather than adding hollow placeholder files.

### 4. Verified Installed Versions (`.venv`)
- `flowtrace==0.1.0` (editable)
- `fastapi==0.165.1`, `uvicorn==0.55.0`, `typer==0.29.3`
- `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `pyyaml==6.0.4`
- `networkx==3.7`, `numpy==2.5.5`, `pillow==12.3.0`
- `pytest==9.2.0`, `httpx==0.29.0`, `ruff==0.17.6`

### 5. Commands & Verification Outcomes
- `.\.venv\Scripts\python.exe -m pip install -e ".[dev]"` -> exited 0
- `.\.venv\Scripts\python.exe -m pytest -q` -> `31 passed`
- `.\.venv\Scripts\python.exe -m ruff check .` -> `All checks passed!`
- `.\.venv\Scripts\python.exe -m flowtrace --help` -> exited 0 (lists `version`, `doctor`, `config`)
- `.\.venv\Scripts\python.exe -m flowtrace version` -> `FlowTrace AI v0.1.0 (Phase 01: Foundation)`
- `.\.venv\Scripts\python.exe -m flowtrace doctor` -> accurately reports Python 3.14.5 venv, installed packages, Git, Node.js, Docker CLI, unavailable Docker daemon, API key presence without values, valid `configs\default.yaml`, and planned unimplemented modules
- `.\.venv\Scripts\python.exe -m flowtrace config` -> emits validated JSON config with no secrets
- Live Uvicorn `/health` check (`GET http://127.0.0.1:18000/health`) -> HTTP `200` with `{"status":"ok","service":"flowtrace-api","version":"0.1.0","environment":"development","phase":"phase-01-foundation",...}`
- Docker build/run -> **not executed** because Docker Desktop daemon is not running on this machine

### 6. Remaining Limitations (Phase 01)
- Procedural graph generation, SVG/PNG rendering, dual solvers, counterfactual twin generation, validation/mutation testing, model adapters, SQLite experiment tracking, and React frontend are not yet implemented.
- Docker image build and container execution remain unverified until Docker Desktop daemon is started.

### 7. Recommended Next Phase
Proceed to **Phase 02: Procedural Industrial System Generator (`flowtrace.generator`)** to deterministically synthesize valid `SceneGraph` topologies across difficulty tiers with collision-free layout coordinates and bypass branches.

---

## Phase 02 — Procedural Synthetic Industrial Diagram Engine (Completed: 2026-12-05)

### 1. Preflight Verification
- Existing test suite: `31 passed`
- Ruff lint: `All checks passed!`
- Existing CLI (`version`, `doctor`, `config`): verified operational

### 2. Files Created or Modified
- Updated Dependencies, Container, & Schemas:
  - `pyproject.toml` (added `resvg-py>=0.5.0,<1.0.0`)
  - `Dockerfile` (added `fontconfig` and `fonts-dejavu-core` for Linux SVG text rasterization)
  - `src/flowtrace/schemas/scene.py` (added `ComponentType.FILTER`)
  - `src/flowtrace/schemas/generation.py` (added `TopologyFamily`, `VisualTheme`, `StructuralMetrics`, `SceneValidationResult`, `DatasetManifest`, etc.)
  - `src/flowtrace/schemas/__init__.py`
- Procedural Generator & Layout (`src/flowtrace/generator/`):
  - `src/flowtrace/generator/__init__.py`
  - `src/flowtrace/generator/difficulty.py`
  - `src/flowtrace/generator/topology.py`
  - `src/flowtrace/generator/layout.py`
  - `src/flowtrace/generator/pipeline.py`
- SVG & PNG Renderer (`src/flowtrace/renderer/`):
  - `src/flowtrace/renderer/__init__.py`
  - `src/flowtrace/renderer/themes.py`
  - `src/flowtrace/renderer/symbols.py`
  - `src/flowtrace/renderer/svg.py`
  - `src/flowtrace/renderer/raster.py`
  - `src/flowtrace/renderer/contact_sheet.py`
- Scene Validation (`src/flowtrace/validation/`):
  - `src/flowtrace/validation/__init__.py`
  - `src/flowtrace/validation/scene_validator.py`
- CLI & Docs:
  - `src/flowtrace/cli.py` (added `generate-scenes` command; added `resvg_py` check in `doctor`)
  - `README.md`, `docs/ARCHITECTURE.md`, `docs/BUILD_LOG.md`
- Tests:
  - `tests/unit/test_generator.py`
  - `tests/unit/test_renderer_and_validation.py`
  - `tests/integration/test_generate_scenes_cli.py`

### 3. Rendering Technology Selection
- Selected **`resvg-py==0.5.0`** (`cp310-abi3` compiled Rust `resvg` wheel) paired with **Pillow `12.3.0`** for cross-platform SVG-to-PNG rasterization without Cairo/GTK DLL issues on Windows.
- Linux Docker containers require `fontconfig` + `fonts-dejavu-core` (added to `Dockerfile`) so `resvg` resolves sans-serif label fonts.

### 4. Implemented Topology Families & Themes
- Topology Families: `linear`, `parallel_branching`, `bypass`, `converging`, `multi_stage`, `recirculation`
- Difficulty Levels: `1` (4–7 components), `2` (8–12), `3` (13–20), `4` (21–30), `5` (31–45), plus `mixed` (targets not yet empirically calibrated with model evaluation)
- Visual Themes: `engineering` (default), `monochrome`, `blueprint` (all states encoded via shape/pattern + explicit text tags, not color alone)

### 5. Verified Test, Lint & Sample Dataset Metrics
- `.\.venv\Scripts\python.exe -m pytest -q`: **58 passed** (31 Phase 01 + 27 Phase 02 tests)
- `.\.venv\Scripts\python.exe -m ruff check .`: **All checks passed!**
- Sample Dataset 1 (`datasets/phase02_demo`, `ds_b0c206b6a40c`, seed=42, difficulty=mixed, theme=engineering):
  - Accepted: `30/30` | Rejected attempts: `0` | Duration: `7.37s`
  - Average components: `19.13` | Average edges: `18.77`
  - Topology distribution: `{'bypass': 5, 'converging': 5, 'linear': 5, 'multi_stage': 5, 'parallel_branching': 5, 'recirculation': 5}`
  - Difficulty distribution: `{'1': 6, '2': 6, '3': 6, '4': 6, '5': 6}`
  - Contact sheet: `datasets/phase02_demo/contact_sheet.png`
- Sample Dataset 2 (`datasets/phase02_themes`, `ds_a039465149f6`, seed=2026, difficulty=mixed, theme=mixed):
  - Accepted: `12/12` | Rejected attempts: `0` | Duration: `2.93s`
  - Theme distribution: `{'blueprint': 4, 'engineering': 4, 'monochrome': 4}`
- Reproducibility check: Regenerating `count=30, seed=42, difficulty=mixed` produced identical `dataset_id` (`ds_b0c206b6a40c`), all `30/30` `scene_id`s, all `30/30` `scene.json` SHA-256 hashes, and all `30/30` `diagram.svg` SHA-256 hashes.
- Docker verification: **Not executed** (Docker Desktop daemon not running in this environment).

### 6. Recommended Next Phase
Proceed to **Phase 03: Deterministic Solvers & Visual Question Engine (`flowtrace.reasoning`, `flowtrace.tasks`)** using dual independent reachability solvers and template-grounded question synthesis over the generated `SceneGraph`s.

---

## Phase 03 — Deterministic Solvers and Visual Question Factory (Completed: 2026-12-05)

### 1. Preflight Verification
- Existing test suite: `58 passed`
- Ruff lint: `All checks passed!`
- Visual inspection of representative Phase 02 diagrams (`scene_000003`, `scene_000008`, etc.) confirmed distinct state markings, check valves, directional arrows, and crossing hops.

### 2. Files Created or Modified
- Reasoning Semantics & Docs:
  - `docs/METHODOLOGY.md`, `docs/VALIDATION.md`, `docs/ARCHITECTURE.md`, `README.md`, `docs/BUILD_LOG.md`
- Schemas:
  - `src/flowtrace/schemas/task.py` (added `AnswerType.CATEGORICAL`, `AnswerType.HOP_COUNT`, `UNREACHABLE_SENTINEL`)
  - `src/flowtrace/schemas/question.py` (`QuestionFamily`, `GraphMode`, `QuestionSpec`, `SolverResult`, `TaskComplexityMetadata`, `BenchmarkTaskRecord`, `RejectedTaskRecord`, `TaskValidationReport`, `TaskGenerationReport`, `TaskDatasetManifest`)
  - `src/flowtrace/schemas/__init__.py`
- Dual Independent Solvers (`src/flowtrace/reasoning/`):
  - `src/flowtrace/reasoning/__init__.py`
  - `src/flowtrace/reasoning/primary_solver.py` (`NetworkXSolver`)
  - `src/flowtrace/reasoning/secondary_solver.py` (`NativePythonSolver` — zero NetworkX imports)
- Visual Question Factory (`src/flowtrace/tasks/`):
  - `src/flowtrace/tasks/__init__.py`
  - `src/flowtrace/tasks/templates.py`
  - `src/flowtrace/tasks/complexity.py`
  - `src/flowtrace/tasks/factory.py`
- Task Validation & CLI:
  - `src/flowtrace/validation/task_validator.py`
  - `src/flowtrace/validation/__init__.py`
  - `src/flowtrace/cli.py` (`generate-tasks`, `validate-tasks`, `inspect-task`, `dataset-stats`)
- Tests & Audit:
  - `tests/fixtures/scene_fixtures.py`
  - `tests/unit/test_solvers_fixtures.py`
  - `tests/unit/test_question_factory_and_validation.py`
  - `tests/integration/test_task_pipeline_cli.py`
  - `datasets/phase03_benchmark/audit_report.md` (12 manually inspected tasks)

### 3. Benchmark Dataset Metrics (`datasets/phase03_benchmark`, `bmk_29aaaa2aa774`)
- Source scene dataset: `datasets/phase02_demo` (`ds_b0c206b6a40c`, 30 scenes)
- Master seed: `42`
- Total eligible unique candidates evaluated: `1558`
- Accepted tasks: `300` | Rejected tasks: `0` | Semantic duplicates: `0`
- Pre-rejection solver agreement rate: `1.0000` (`0` disagreements)
- Unique scenes referenced: `30` (1 PNG per unique scene under `images/`, zero per-task image duplication)
- Generation duration: `2.16s` | Validation duration: `1.48s` (`validate-tasks` standalone: `1.12s`)
- Question family distribution (11 families):
  `alternative_routing: 8`, `component_counting: 44`, `critical_component: 23`, `direct_connectivity: 44`, `directed_cycle_detection: 15`, `multi_hop_path: 39`, `operational_reachability: 22`, `physical_reachability: 44`, `state_recognition: 43`, `unique_shortest_path: 12`, `upstream_dependency: 6`
- Difficulty distribution: `1: 39`, `2: 55`, `3: 50`, `4: 71`, `5: 85`
- Human audit: `12` representative tasks spanning all 11 families and all 5 difficulty levels manually verified against rendered PNGs (`datasets/phase03_benchmark/audit_report.md`); remaining `288` passed automated verification only.

### 4. Recommended Next Phase
Proceed to **Phase 04: Counterfactual Twin Engine & Expanded Mutation Testing (`flowtrace.counterfactual`)** to generate layout-invariant semantic and appearance twin pairs over these validated tasks.

---

## Phase 04 & 05 — Counterfactual Twin Engine and Validation Laboratory (Completed: 2026-12-05)

### 1. Preflight Verification
- Existing test suite: `70 passed` (`.\.venv\Scripts\python.exe -m pytest -q`)
- Ruff lint: `All checks passed!`
- Phase 03 benchmark validation: `validate-tasks --dataset datasets/phase03_benchmark` -> `PASSED | Valid: 300/300 | Invalid: 0 | Disagreements: 0`
- Model-facing export (`datasets/phase03_benchmark/model_tasks.jsonl`) verified free of `reference_answer`, `scene_id`, or `question_spec`.
- Docker daemon unavailable on Windows host; container build/execution explicitly not claimed.

### 2. Files Created or Modified
- Schemas:
  - `src/flowtrace/schemas/counterfactual.py` (`PairCategory`, `InterventionOperator`, `AnswerRelationship`, `VisualDiffStats`, `CounterfactualPairRecord`, `RejectedPairRecord`, `TwinGenerationReport`, `TwinValidationReport`, `TwinDatasetManifest`)
  - `src/flowtrace/schemas/mutation.py` (`MutationCategory`, `MutationOutcome`, `MutationCaseResult`, `MutationReport`)
  - `src/flowtrace/schemas/__init__.py`
- Layout & Rendering Enhancements:
  - `src/flowtrace/generator/layout.py` (canonical minimum canvas clamp `max(1024, ...)` x `max(420, ...)` stored consistently in `metadata`)
  - `src/flowtrace/renderer/themes.py`, `symbols.py`, `svg.py`, `__init__.py` (backwards-compatible `RenderStyleOptions`: `pipe_stroke_width`, `font_size`, `grid_opacity`)
  - `src/flowtrace/validation/scene_validator.py` (added `component_labels_rendered` and `directional_arrows_present` SVG checks)
- Counterfactual Twin Engine (`src/flowtrace/counterfactual/`):
  - `operators.py` (`apply_valve_state_intervention`, `apply_pump_state_intervention`, `apply_bypass_availability_intervention`, `apply_direction_reversal_intervention`, `apply_appearance_intervention`, `find_bypass_valve_ids`, `find_reversible_connection_ids`)
  - `diff.py` (`SemanticDiffReport`, `verify_semantic_and_layout_invariance`)
  - `visual_diff.py` (`compute_visual_diff`, Pillow + NumPy diff mask + bounding-box verification)
  - `generator.py` (`generate_twin_dataset` producing 50/20/30 balanced twins + opaque `model_tasks.jsonl`)
  - `audit.py` (`write_twin_audit_gallery` generating internal `audit/audit_report.md`, `audit/gallery.html`, and `audit/masks/*.png`)
- Validation & Mutation Laboratory (`src/flowtrace/validation/`):
  - `twin_validator.py` (`validate_twin_pair`, `validate_twin_dataset`)
  - `mutation_lab.py` (`run_mutation_laboratory`)
- Pure Evaluation Metrics (`src/flowtrace/evaluation/`):
  - `metrics.py` (`ModelPredictionRecord`, `MetricRatio`, `PairEvaluationMetrics`, `compute_pair_evaluation_metrics`)
- CLI & Tests:
  - `src/flowtrace/cli.py` (`generate-twins`, `validate-twins`, `mutation-test`, `twin-stats`, `inspect-pair`)
  - `tests/unit/test_counterfactual_operators_and_diff.py`
  - `tests/unit/test_twin_validation_and_metrics.py`
  - `tests/integration/test_twins_and_mutation_cli.py`

### 3. Counterfactual Twin Dataset Metrics (`datasets/phase04_twins`, `twins_ffaf547f9d0c`)
- Source task dataset: `datasets/phase03_benchmark` (`bmk_29aaaa2aa774`, 300 validated tasks across 30 scenes)
- Master seed: `42`
- Total candidates evaluated: `856` | Accepted pairs: `100/100` | Rejected candidates: `26` (`solver_failure_or_ineligible_twin`) | Solver disagreements: `0`
- Category distribution: `answer_changing_semantic: 50`, `answer_preserving_semantic: 20`, `appearance_only: 30`
- Operator distribution: `bypass_availability: 14`, `direction_reversal: 18`, `pump_state: 19`, `valve_state: 19`, `font_scale: 8`, `stroke_weight: 8`, `theme_blueprint: 7`, `theme_monochrome: 7`
- Coverage: `9` question families, `5` difficulty levels (`1: 14, 2: 34, 3: 8, 4: 31, 5: 13`), `6` topology families, `5` answer types (`boolean: 2, categorical: 19, component_set: 53, hop_count: 15, integer: 11`)
- Standalone validation (`flowtrace validate-twins`): `PASSED | Valid: 100/100 | Invalid: 0 | Disagreements: 0 | Duration: 11.73s`

### 4. Mutation Validation Laboratory (`reports/mutation_report.json`)
- Total experiments: `69` | Applicable faults: `57` | Killed: `57` | Survived: `0` | Equivalent: `2` | Execution errors: `0`
- Mutation score: `1.0000` (`57 / 57`) | Controls: `10` | False rejections: `0` (`0.0000` rate) | Duration: `1.91s`
- Category breakdown:
  - `ground_truth`: `13` killed
  - `graph`: `15` killed, `2` equivalent
  - `rendering`: `12` killed
  - `twin_integrity`: `12` killed
  - `solver`: `5` killed
  - `control`: `10` valid controls accepted (`0` false rejections)

### 5. Visual Inspection & Model-Facing Leakage Verification
- Audited representative rendered PNG pairs & visual diff masks (`datasets/phase04_twins/audit/audit_report.md` & `gallery.html`):
  - Category A (`ftp_60f13e6703884b`, `bypass_availability` on `V02`, L2 `bypass`): confirmed pixel-identical layout except `V02 [OPEN] -> [CLOSED]`, diff mask bbox tightly aligned around `V02`, answer shifting `5 -> UNREACHABLE`.
  - Category B (`ftp_f1c8f7fa8f1f29`, `direction_reversal` on `E05`, L2 `converging`): confirmed arrowheads reversed cleanly between `T02` and closed `V02` inside target bbox while operational upstream answer `['T01']` remained preserved.
  - Category C (`ftp_0b61b91dcb4635`, `theme_blueprint`, L4 `multi_stage`): confirmed identical layout/coordinates under dark blueprint theme preserving physical reachability `['T04', 'T05', 'T06']`.
- Audited `datasets/phase04_twins/model_tasks.jsonl`: opaque `ft_<hex>` IDs and `images/img_<hex>.png` paths only; zero `reference_answer`, `pair_id`, `pair_category`, or `intervention_operator` fields exposed.

### 6. Recommended Next Phase
Proceed to **Phase 06: Frontier Multimodal Model Evaluation, Research Analytics & Interactive Dashboard (`flowtrace.evaluation`, `flowtrace.analytics`, `frontend/`)** when ready.

---

## Phase 06 — Frontier Multimodal Model Evaluation and Research Analytics (Completed: 2026-12-05)

### 1. Preflight Verification
- Existing test suite: `78 passed` (`.\.venv\Scripts\python.exe -m pytest -q`)
- Ruff lint: `All checks passed!`
- Phase 03 benchmark validation: `bmk_29aaaa2aa774 | PASSED | Valid: 300/300 | Invalid: 0 | Disagreements: 0`
- Phase 04 twin validation: `twins_ffaf547f9d0c | PASSED | Valid: 100/100 | Invalid: 0 | Disagreements: 0`
- Mutation report verified: `69` total experiments, `57/57` applicable faults killed (`mutation_score=1.0`), `0/10` control false rejections.
- Provider credentials status (values never read/printed): `ANTHROPIC_API_KEY: configured`, `GEMINI_API_KEY: not set`, `OPENAI_API_KEY: not set`.
- Docker daemon unavailable (`docker_daemon: unavailable`); container checks not claimed.

### 2. Files Created or Modified
- Dependencies & Environment Template:
  - `pyproject.toml` (added `anthropic>=2.0.0`, `google-genai>=3.0.0`, `openai>=3.0.0`, `python-dotenv>=1.0.0`; installed `anthropic==2.17.0`, `google-genai==3.7.0`, `openai==3.65.0`)
  - `.env.example` (placeholder keys and optional eval budget defaults)
- Schemas:
  - `src/flowtrace/schemas/evaluation.py` (moved `MetricRatio`, `ModelPredictionRecord`, `PairEvaluationMetrics` cleanly into `schemas/` to avoid `schemas -> evaluation` circular imports; added `ProviderName`, `ExecutionKind`, `EvaluationMode`, `ModeSelection`, `ResponseStatus`, `FailureCategory`, `SamplingStrategy`, `ExperimentStatus`, `BudgetConfig`, `SamplingConfig`, `ProviderCapabilities`, `ProviderCallRequest`, `ProviderCallResult`, `ParsedAnswerResult`, `SelectedTaskEntry`, `TaskOutcomeRecord`, `FailureCaseRecord`, `ExperimentRecord`, `DryRunPlan`, `BootstrapInterval`, `ModeMetricsSummary`, `AblationMetrics`, `CounterfactualAnalyticsSummary`, `ExperimentAnalyticsReport`)
  - `src/flowtrace/schemas/__init__.py`
- Evaluation Engine (`src/flowtrace/evaluation/`):
  - `prompt.py` (`PROMPT_VERSION="flowtrace_eval_v1.0"`, `STANDARD_SYSTEM_PROMPT`, `compute_prompt_hash`, `build_model_payload` enforcing `ModelFacingTask` isolation)
  - `parser.py` (`parse_model_response`, `score_parsed_answer` with uniform outer-fence-only JSON policy)
  - `providers.py` (`AnthropicProvider`, `GeminiProvider`, `OpenAIProvider`, `MockProvider`, `create_provider`, `list_provider_statuses`, `estimate_cost_usd` returning `None` when pricing unavailable)
  - `sampler.py` (`sample_benchmark_tasks`, `sample_twin_pairs` with seeded `balanced`/`proportional` stratification, deduplicated complete twin pairs, randomized order)
  - `store.py` (`ExperimentStore` transactional SQLite database at `experiments/flowtrace.db` with `WAL`, 9 provenance/outcome/error/usage tables, and idempotent resumption)
  - `failures.py` (`classify_single_task_failure`, `derive_pair_outcome_rows`, `extract_representative_failures`)
  - `analytics.py` (`compute_experiment_analytics` with grouped breakdowns, ablation gain, counterfactual analytics, and clustered scene/pair bootstrap CIs)
  - `runner.py` (`build_dry_run_plan`, `run_evaluation`, `resume_experiment` counting retries toward `max_requests`)
  - `reports.py` (`generate_experiment_report` exporting JSON, CSV, and `research_report.md` with explicit LIVE vs MOCK warnings)
  - `metrics.py`, `__init__.py`
- CLI, Read-Only Backend API, & Tests:
  - `src/flowtrace/cli.py` (`providers`, `evaluate`, `evaluate-twins`, `experiments`, `report`, `resume`)
  - `src/flowtrace/api/app.py` (`/api/health`, `/api/datasets`, `/api/datasets/{id}/stats`, `/api/experiments`, `/api/experiments/{id}`, `/api/experiments/{id}/metrics`, `/api/experiments/{id}/failures`, `/api/pairs`)
  - `tests/unit/test_eval_providers_prompt_parser.py`
  - `tests/unit/test_eval_sampler_runner_store.py`
  - `tests/integration/test_eval_reports_cli_and_api.py`

### 3. Mock Verification, Dry-Runs & Pending Live Status
- Verified Anthropic live dry-runs (zero paid requests made):
  - `evaluate --dataset datasets/phase03_benchmark --provider anthropic --model claude-sonnet-4-20250514 --count 20 --mode both --seed 42 --max-requests 40 --dry-run` -> `20` tasks x `2` modes = `40` planned requests, `credentials_configured=true`.
  - `evaluate-twins --dataset datasets/phase04_twins --provider anthropic --model claude-sonnet-4-20250514 --pairs 20 --seed 42 --max-requests 40 --dry-run` -> `20` complete twin pairs (`33` unique tasks), `33` planned requests.
- Executed full deterministic mock benchmark & twin experiments persisted in `experiments/flowtrace.db` with portable reports under `reports/mock_evaluation/` (`mock_93b073dd4329`, `40/40` succeeded, explicitly labeled `MOCK`) and `reports/mock_twin_evaluation/` (`mock_775dbe689701`, `33/33` succeeded across `20` pairs, explicitly labeled `MOCK`).
- **Authorized Live Stage A Smoke Test (`seed=42`, `count=5`, `max-requests=5`, `retries=0`)**:
  - Updated `AnthropicProvider` (`providers.py`) after `exp_3742e6507538` revealed locally (`0.08–0.11ms`, zero network requests sent) that `anthropic==2.17.0` rejects `temperature` on `Messages.create`, and updated `sampler.py` primary-dimension interleaving so 5-task runs cover all 5 requested families (`component_counting`, `state_recognition`, `operational_reachability`, `multi_hop_path`, `alternative_routing`).
  - Executed authorized 5-request live run (`exp_58b2a390dff0`) on `claude-sonnet-4-20250514` and exported report under `reports/stage_a_live/`: all 5 `/v1/messages` calls reached the configured Anthropic endpoint (`ANTHROPIC_BASE_URL` set, latencies `43.48s–48.17s`) and failed cleanly with HTTP `403 PermissionDeniedError` (`该令牌无权访问模型 claude-sonnet-4-20250514` / token lacks permission for model `claude-sonnet-4-20250514`, `new_api_error`), `0` tokens billed, `0` mock substitutions. Stopped immediately per budget cap.

### 4. Recommended Next Phase
Provide an enabled multimodal Anthropic model ID (or direct Anthropic API key/endpoint) to re-run Stage A before Stage B/C, then proceed to **Phase 07: Interactive Research Dashboard (`frontend/`)** when instructed.

---

## Phase 07 — Interactive Visual Intelligence Research Dashboard (Completed: 2026-12-06)

### 1. Files Created or Modified
- Read-Only Backend Dashboard Extensions (`src/flowtrace/api/`):
  - `src/flowtrace/api/dashboard_service.py` (`build_overview_stats`, `scan_datasets`, `resolve_safe_dataset_file`, `build_twin_explorer_items`, `list_playground_scenes`, `run_playground_simulation`, `validate_allowed_report_filename`)
  - `src/flowtrace/api/app.py` (added CORS for local Vite origins plus `/api/overview`, `/api/datasets/{id}/tasks`, `/api/datasets/{id}/tasks/{task_id}`, `/api/datasets/{id}/files/{file_path}`, `/api/datasets/{id}/validation-report`, `/api/reports/{id}/download/{filename}`, `/api/twins/search`, `/api/twins/random`, `/api/validation/mutation`, `/api/validation/mutation/download`, `/api/playground/scenes`, and `/api/playground/simulate`)
- React + TypeScript + Vite Frontend (`frontend/`):
  - `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts` (`/api` proxy to `127.0.0.1:8000`), `frontend/index.html`, `frontend/src/index.css`
  - `frontend/src/types/api.ts`, `frontend/src/api/client.ts`
  - `frontend/src/components/Layout.tsx`, `frontend/src/components/ImageModal.tsx`
  - `frontend/src/sections/ResearchOverview.tsx` (real overview metrics, safety/scope notice, Stage A blocker banner, interactive 6-stage pipeline)
  - `frontend/src/sections/DatasetExplorer.tsx` (paginated task listing, search & 5 filters, zoomable PNGs, Reveal Answer toggle, complexity & dual-solver proofs)
  - `frontend/src/sections/CounterfactualTwinLab.tsx` (side-by-side / diff mask viewer, filters, Random Pair button, optional model overlay, plus deterministic zero-LLM Scene Playground)
  - `frontend/src/sections/ModelEvaluation.tsx` (strict LIVE vs. MOCK separation, Stage A blocker explanation, 6 Recharts visualizations, Failure Case Explorer)
  - `frontend/src/sections/ValidationLaboratory.tsx` (solver agreement, dataset validation stats, mutation score `1.0000` across 69 experiments, category filters, downloadable JSON)
  - `frontend/src/sections/MethodologyView.tsx` (formal graph semantics, dual solver protocol, dataset checksums, CLI commands, downloadable JSON/CSV/Markdown reports)
  - `frontend/src/App.tsx`, `frontend/src/main.tsx`
- Tests & Docs:
  - `tests/integration/test_dashboard_api.py`, `tests/integration/test_eval_reports_cli_and_api.py`
  - `README.md`, `docs/BUILD_LOG.md`

### 2. Verification Results
- Backend tests (`.\.venv\Scripts\python.exe -m pytest -q`): `92 passed`
- Ruff lint (`.\.venv\Scripts\python.exe -m ruff check .`): `All checks passed!`
- Frontend TypeScript (`npm run typecheck`): passed (`tsc --noEmit`)
- Frontend Production Build (`npm run build`): `dist/` built cleanly (`vite build`, `5.67s`)
- Live HTTP integration against running Vite (`http://127.0.0.1:5173`) & FastAPI (`http://127.0.0.1:8000`): verified `200 OK` across `/`, `/api/overview`, `/api/twins/search`, `/api/validation/mutation`, and `/api/datasets/.../files/...png`.
- Browser visual verification limitation: Chrome remote debugging (`DevToolsActivePort`) was unavailable in this environment, so live Chrome rendering was not executed (`chrome_devtools` reported connection unavailable).
- Live model findings:
  - **Gemini Live Stage A Smoke Test (`exp_708d813ce451`) — Succeeded (`5/5` completed)**:
    - Loaded `GEMINI_API_KEY` securely from `.env` (`config.py` updated to load `.env` when `env is None`), updated `GeminiProvider` (`providers.py`) with IPv4-bound `httpx.Client(local_address="0.0.0.0")` (eliminating 121s NAT64 IPv6 timeouts -> 1.58s connect) and `ThinkingConfig(thinking_budget=0)` for 2.5 models, and added `404 NOT_FOUND` + auth/perm fail-fast in `runner.py`.
    - `gemini-2.5-flash` returned `404 NOT_FOUND` (`exp_65c4ee542078`, deprecated for new keys) with Google recommending `gemini-3.5-flash-lite`.
    - `gemini-3.5-flash-lite` (`exp_708d813ce451`, seed `42`, `5` tasks across 5 distinct families) completed **5/5** requests cleanly (`0` invalid JSON, `0` API errors): `80.0%` (`4/5` correct: `operational_reachability`, `alternative_routing`, `state_recognition`, `component_counting` correct; `multi_hop_path` `ft_2028a84ddcad62` predicted `7` vs reference `5`), latency `1527–3843ms`, tokens `6,598` in / `61` out, cost `unknown`. Exported to `reports/stage_a_gemini_live/`.
  - **Anthropic Stage A (`exp_58b2a390dff0`)**: Remains blocked (`403 PermissionDeniedError` on `claude-sonnet-4-20250514`).
  - **UI Palette Update**: Replaced dark-navy/neon-cyan theme across `frontend/` with a Linear/Vercel-inspired neutral carbon-graphite (`#0A0A0B` canvas, `#121214` cards, `#27272A` borders) and `#E4E4E7` / `#818CF8` chart & indicator palette.
- Docker daemon remains unavailable (`docker_daemon: unavailable`).

---

## Phase 08 — Production Integration, Docker & Final Repository Audit (Completed: 2026-12-06)

### 1. Critical Fixes & Production Hardening
- **Missing Core Dependency Resolved (`pyproject.toml`, `requirements-prod.txt`)**:
  - Moved `httpx>=0.27.0,<1.0.0` from `[project.optional-dependencies] dev` into core `dependencies` so `GeminiProvider` runs cleanly in production non-dev installs.
  - Added pinned runtime lock list `requirements-prod.txt` (15 runtime packages, excluding `pytest`/`ruff`).
- **Docker Production Stack (`Dockerfile`, `docker-compose.yml`, `.dockerignore`, `src/flowtrace/api/app.py`)**:
  - Updated `Dockerfile` to a multi-stage build (`node:22.14.0-alpine3.21` running `npm ci && npm run build` -> `python:3.12.11-slim-bookworm` running as non-root `flowtrace`), baking `configs/`, `datasets/`, `experiments/`, `reports/`, and `/app/frontend/dist`.
  - Updated `src/flowtrace/api/app.py` to serve built `frontend/dist` assets (`/assets`, `/`, SPA fallback) cleanly while returning `404` for unknown `/api/*` paths, and added `http://127.0.0.1:8000` / `http://localhost:8000` to CORS.
  - Updated `docker-compose.yml` to use `env_file` (`required: false`) without inline secret interpolation, ensuring `docker compose config` never echoes keys and allowing zero-credential offline startup.
  - Created `.dockerignore` excluding `.git/`, `.venv/`, `.env`, `.env.*`, `node_modules/`, caches, and temporary artifacts.
- **Benchmark Candidate Accounting Reconciliation (`schemas/question.py`, `tasks/factory.py`, `api/dashboard_service.py`, `frontend/`)**:
  - Added `CandidateAccounting` (`datasets/phase03_benchmark`, `bmk_29aaaa2aa774`): `826` pre-enumeration structural ineligible slots -> `1,558` enumerated eligible candidates -> `0` semantic duplicates -> `1,558` attempted dual-solver & bundle validations -> `0` validation failures -> `1,258` eligible unselected candidates (balanced 300-task sampling) -> `300` accepted benchmark tasks (`1,558/1,558` pre-selection and `300/300` exported solver consensus).
  - Updated `ResearchOverview.tsx` and `ValidationLaboratory.tsx` to display every stage count and explicit denominators, never misclassifying unselected candidates as validation failures.
- **Dashboard Hardening (`frontend/src/sections/ModelEvaluation.tsx`)**:
  - Removed `?? 0` fallback coercion on unavailable chart metrics so `null` accuracies render `"Not evaluated"` rather than `0%` bars; replaced raw exception dumps in Failure Case Explorer with concise summaries + expandable `<details>` technical details; removed hardcoded experiment IDs from banners.
  - Switched `frontend/` Tailwind integration from `@tailwindcss/vite` v4 native `.node` (`lightningcss.win32-x64-msvc.node` blocked by Windows App Control after clean `npm ci`) to pure-JS `tailwindcss@^3.4.17` + `postcss` + `autoprefixer`, restoring clean `npm ci && npm run build`.
- **One-Command Benchmark Reproduction (`src/flowtrace/cli.py`)**:
  - Updated `doctor` / `version` metadata cleanly (`phase-08-production-audit`, `httpx` in core deps, empty `unimplemented_modules`).
  - Added `flowtrace reproduce --profile quick|full` executing seeded scene generation, task generation, counterfactual twin generation, mutation laboratory, and optional `MOCK` report exports with zero external API keys.
- **Documentation, License & Submission Evidence (`README.md`, `LICENSE`, `docs/`, `submission/`)**:
  - Added MIT `LICENSE`, updated `docs/ARCHITECTURE.md` and `docs/VALIDATION.md`, rewrote `README.md`, and assembled `submission/` (`SUBMISSION_CHECKLIST.md`, `PROJECT_SUMMARY.md`, `REPRODUCTION_GUIDE.md`, `BENCHMARK_STATISTICS.json`, `VALIDATION_SUMMARY.json`, `MODEL_EVALUATION_SUMMARY.json`, `KNOWN_LIMITATIONS.md`, `screenshots/README.md`, and verified `sample_outputs/`).

### 2. Final Verification Results
- **Ruff lint (`python -m ruff check .`)**: `All checks passed!`
- **Pytest suite (`python -m pytest -q`)**: `94 passed, 1 warning in 52.76s`
- **Frontend build (`npm run typecheck && npm run build`)**: passed (`tsc -b && vite build`, `3.46s`, `dist/index.html 0.83 kB`, CSS `20.88 kB`, JS `731.17 kB`)
- **CLI validation**:
  - `flowtrace validate-tasks --dataset datasets/phase03_benchmark`: `PASSED | Valid: 300/300 | Invalid: 0 | Disagreements: 0 | Duration: 0.46s`
  - `flowtrace validate-twins --dataset datasets/phase04_twins`: `PASSED | Valid: 100/100 | Invalid: 0 | Disagreements: 0 | Duration: 7.54s`
  - `flowtrace mutation-test --dataset datasets/phase04_twins --output reports/final_mutation_report.json`: `69 experiments | 57/57 applicable killed (1.0000) | 2 equivalent | 0/10 control false rejections | 1.16s`
  - `flowtrace reproduce --profile quick`: `12 scenes | 60/589 candidates | 20 twins | 56/56 mutation score (1.0000)`
- **Reproducibility & Security Audit**: Verified SHA-256 manifest checksums & zero leakage across `300` benchmark + `148` twin `model_tasks.jsonl` rows; verified SQLite `flowtrace.db`, `reports/`, and `frontend/dist/` free of API token patterns; verified `.env` excluded by `.gitignore` & `.dockerignore`; `docker compose config --no-interpolate` exit `0` with zero exposed secrets.
- **Docker Execution Blocker**: `docker compose build` / `up` blocked locally because Docker Desktop Linux engine (`//./pipe/dockerDesktopLinuxEngine`) was not running.
- **Live Model Status**: Gemini Stage A smoke test (`exp_708d813ce451`, `gemini-3.5-flash-lite`, `n=5`, image) verified at `80.0%` (`4/5`); Stage B (`40` calls) and Stage C (`27` deduplicated calls across `15` pairs) dry-run budgets verified and awaiting explicit user authorization. Any previously shared API keys should be rotated in provider consoles.

---

## Phase 09 — Final Hackathon Submission & Freeze (Completed: 2026-12-06)

### 1. Submission Deliverables Assembled (`submission/`)
- `submission/FINAL_FACTS.json`: Single source of truth linking every measured count, checksum, consensus denominator, mutation result, build check, live smoke finding, and blocker to its underlying artifact.
- `submission/TECHNICAL_REPORT.md`: Complete 15-section technical report.
- `submission/PRESENTATION_CONTENT.md`: 10-slide hackathon pitch deck grounded strictly in verified evidence.
- `submission/DEMO_SCRIPT.md`: ~3-minute spoken walkthrough script mapped to implemented dashboard flows.
- `submission/PROJECT_DESCRIPTION.md`: Portal-ready title, pitch, ~100-word summary, ~250-word technical description, stack, metrics, and `[MANUAL]` upload placeholders.
- `submission/SUBMISSION_CHECKLIST.md`, `submission/REPRODUCTION_GUIDE.md`, `submission/KNOWN_LIMITATIONS.md`, `submission/EVIDENCE_INDEX.md`.
- `submission/validation/`, `submission/experiments/`, `submission/sample_outputs/`, and `submission/screenshots/README.md`.
- Portable clean archive created at `artifacts/FlowTrace-AI-submission.zip` (secrets, `.venv`, `node_modules`, `frontend/dist`, caches excluded).

### 2. Final Verification Snapshot
- `python -m ruff check .`: `All checks passed!`
- `python -m pytest -q`: `94 passed, 1 warning in 268.10s`
- `flowtrace validate-tasks --dataset datasets/phase03_benchmark`: `PASSED | Valid: 300/300 | Invalid: 0 | Disagreements: 0` (`1.22s`)
- `flowtrace validate-twins --dataset datasets/phase04_twins`: `PASSED | Valid: 100/100 | Invalid: 0 | Disagreements: 0` (`73.52s`)
- `flowtrace mutation-test --dataset datasets/phase04_twins --output reports/final_mutation_report.json`: `69 experiments | 57/57 killed (1.0000) | 2 equivalent | 0/10 control false rejections` (`2.48s`)
- Native HTTP live startup verified against `uvicorn flowtrace.api.app:app` (`127.0.0.1:18123`): `200 OK` on `/`, `/api/health`, `/api/overview`, and `/api/twins/search`.
- Frontend `npm run typecheck`: passed (`0` errors). Existing `frontend/dist/` (`vite build` `3.46s`) intact and served cleanly; subsequent local Windows Vite re-build blocked by OS Application Control on `rollup.win32-x64-msvc.node` (`ERR_DLOPEN_FAILED`). Docker Linux build uses `@rollup/rollup-linux-x64-musl` without Windows App Control, while Docker execution awaits a running Docker daemon.
- Relative markdown link check & workspace secret scan: passed cleanly across all submission docs and artifacts.
