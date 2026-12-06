# FlowTrace AI — Ground Truth & Validation Architecture

## 1. Core Validation Guarantees

Ground truth in FlowTrace AI never relies on an LLM. Every generated scene and benchmark task passes deterministic structural, semantic, and visual checks before admission into a benchmark dataset.

## 2. Phase 01–02 Schema, Config, & Scene Validation (Implemented)

- **SceneGraph integrity** (`flowtrace.schemas.scene`):
  - Unique `component_id` and `connection_id` enforcement, valid endpoints, non-self-loops, `ALLOWED_STATES_BY_COMPONENT`, `extra="forbid"`, and lossless JSON round-tripping.
- **Configuration validation** (`flowtrace.config`):
  - Strict YAML/env validation (`extra="forbid"`) without secret exposure.
- **Automated Scene & Render Validation** (`flowtrace.validation.scene_validator`):
  - Weak physical connectivity, topology-family invariants, canvas bounds, label clipping, pairwise component/label non-overlap, orthogonal collision-free routing, SVG DOM consistency, zero hint leakage, and Pillow PNG decoding/variance verification.

## 3. Phase 03 Dual Independent Solvers & Task Validation (Implemented)

1. **Dual Independent Solvers**:
   - **Primary solver** (`flowtrace.reasoning.primary_solver.NetworkXSolver`): Uses NetworkX directed graphs (`G_phys`, `G_op`), `has_path`, `descendants`, `ancestors`, `shortest_path_length`, `all_shortest_paths`, `all_simple_paths`, and `is_directed_acyclic_graph`.
   - **Secondary independent solver** (`flowtrace.reasoning.secondary_solver.NativePythonSolver`): Pure-Python implementation with **zero NetworkX imports** and no shared graph-building or traversal helpers from `primary_solver`. Uses independent adjacency lists, `collections.deque` BFS, level-DAG shortest-path counting, bounded `on_path` DFS, and 3-color cycle detection.
2. **Task-Level Validation** (`flowtrace.validation.task_validator`):
   - Referenced component existence in `SceneGraph` and visual presence in `diagram.svg`.
   - PNG decoding and non-blank pixel verification.
   - Opaque `task_id` (`ft_<hex>`) and zero reference-answer leakage in `model_tasks.jsonl`.
   - Eligibility & ambiguity enforcement (e.g., `UNIQUE_SHORTEST_PATH` requires `shortest_path_count == 1`; `CRITICAL_COMPONENT` requires an operationally reachable target).
   - Semantic duplicate detection ignoring `template_id` wording.
   - `validate-tasks` recomputes answers using **both** solvers directly from stored `scene.json` and `question_spec` rather than trusting stored validation flags.
3. **Initial Mutation Testing** (`tests/unit/test_question_factory_and_validation.py`, `tests/integration/test_task_pipeline_cli.py`):
   - Deliberate mutations to valve state, pump state, edge direction, graph connectivity, and stored `reference_answer` are verified to trigger validation rejection.

## 4. Phase 04 Counterfactual Twin Validation (`flowtrace.validation.twin_validator`)

Every pair admitted into `datasets/phase04_twins` passes `validate_twin_pair` / `validate_twin_dataset`:
1. **Opaque IDs & Zero Leakage**: Rejects non-opaque `pair_id` (`ftp_<hex>`) and verifies `model_tasks.jsonl` contains zero `reference_answer`, `pair_id`, `pair_category`, or `intervention_operator` fields.
2. **Question & Layout Invariance**: Verifies identical `QuestionSpec` and question text, identical component IDs/types/coordinates, and unchanged SVG geometry/connection routes (other than target arrow endpoints on `direction_reversal`).
3. **Canonical Semantic Diff**: Confirms `0` semantic differences for `appearance_only` and `exactly 1` targeted semantic difference for semantic twins (`verify_semantic_and_layout_invariance`).
4. **Dual-Solver Twin Agreement**: Independently re-solves both `orig_scene` and `twin_scene` via `NetworkXSolver` and `NativePythonSolver`, verifying 100% solver agreement and exact match against `expected_answer_relationship` (`changed` vs. `preserved`).
5. **Visual Diff Verification (`compute_visual_diff`)**: Raster-compares original and twin PNGs via Pillow + NumPy, confirming identical dimensions, visible change strictly inside the target component/edge bounding box for semantic pairs, `<= 0.002` unintended pixel fraction outside the header/target bbox, and clear red-overlay diff masks (`audit/masks/`).

Observed Phase 04 dataset (`datasets/phase04_twins`, `twins_ffaf547f9d0c`, `seed=42`):
- `100 / 100` accepted twin pairs validated cleanly (`0` invalid, `0` solver disagreements, `11.73s` standalone `validate-twins`).
- Category balance: `50` `answer_changing_semantic`, `20` `answer_preserving_semantic`, `30` `appearance_only`.

## 5. Phase 05 Mutation Validation Laboratory (`flowtrace.validation.mutation_lab`)

FlowTrace AI tests its own validators via `flowtrace mutation-test`, injecting controlled faults across five mutation classes plus equivalent non-answer-changing cases and valid unmodified controls (`reports/mutation_report.json`):
- **Ground Truth & Answer Integrity (`13` faults)**: flipped booleans, corrupted hop counts/integers/sets, swapped `reference_answer` or solver answer, wrong `UNREACHABLE` sentinel, stale answers after structural mutation.
- **Graph & Topology Integrity (`17` mutations: `15` applicable faults + `2` equivalent)**: broken endpoints, self-loops, disconnected components, topology-violating bypasses/cycles, blocking critical edges, plus `2` explicitly tracked non-blocking `equivalent` mutations.
- **Visual & Rendering Consistency (`12` faults)**: missing labels, missing directional arrows, closed/open valve mismatch in SVG, overlapping component coordinates, unreadable/blank PNGs.
- **Counterfactual Twin Integrity (`12` faults)**: double semantic edits, unintended component position shifts, question wording drift, wrong `expected_answer_relationship`, unchanged twin PNG, semantic edits inside appearance-only pairs.
- **Independent Solver Faults (`5` faults)**: temporary patched solver bugs ignoring valve closure, pump `off` state, arrow directionality, or check-valve blockages.
- **Unmodified Controls (`10` pairs across Categories A/B/C)**: verifying `0` false rejections.

Observed `mutation-test` result on `datasets/phase04_twins` (`reports/mutation_report.json`):
- `69` total experiments (`57` applicable faults, `2` equivalent, `10` controls, `0` execution errors)
- **Killed**: `57 / 57` | **Survived**: `0` | **Mutation Score**: `1.0000`
- **False Rejection Rate on Controls**: `0 / 10` (`0.0000`)

## 6. Phase 06 Evaluation Integrity, Leakage Prevention & Provenance Validation (`flowtrace.evaluation`)

- **Model-Facing Leakage Guard**: `sample_benchmark_tasks`, `sample_twin_pairs`, and `build_model_payload` validate `model_tasks.jsonl` against forbidden ground-truth and counterfactual metadata keys and reject non-`ModelFacingTask` payloads.
- **Strict Deterministic Response Parsing (`flowtrace.evaluation.parser`)**: Uniform policy across all providers accepts raw JSON objects (`{"answer": ...}`) or a single outer Markdown fence, validates exact types (`bool` vs `int` separation, regex component IDs, duplicate-free sets, explicit `UNREACHABLE`), rejects arbitrary prose substring extraction, and scores solely via deterministic `compare_answers`.
- **Credential & Provider Isolation**: Missing credentials raise `ProviderCredentialError` rather than falling back to `MockProvider`; unsupported models raise `UnsupportedCapabilityError` rather than silently substituting models; exception strings redact keys if echoed.
- **Transactional SQLite Provenance & Idempotent Resumption (`flowtrace.evaluation.store`)**: Persists datasets, experiments, configs, selected tasks, raw/parsed responses, API errors, evaluation outcomes, pair outcomes, and usage totals under `UNIQUE(experiment_id, task_id, evaluation_mode)` constraints so `resume` skips completed tasks and never exceeds `max_requests` (counting retries).

## 7. Phase 07–08 Interactive Validation & Candidate Accounting Reconciliation

- **Interactive Validation & Dashboard Verification (`frontend/` + `/api/validation/mutation`)**:
  - The Validation Laboratory UI exposes live dual-solver consensus with explicit denominators (`1,558 / 1,558` pre-selection candidates; `300 / 300` exported benchmark tasks), twin validation (`100 / 100` valid pairs; `26` solver-ineligible rejections during search across `856` candidates), and downloadable `mutation_report.json` (`57 / 57` killed applicable mutations, `2` equivalent, `0 / 10` control false rejections).
- **Candidate Accounting Reconciliation (`bmk_29aaaa2aa774`)**:
  - `826` structural template slots excluded pre-enumeration (e.g., physically unreachable `(src, dst)` pairs, `< 2` simple routes for `alternative_routing`, non-unique shortest paths).
  - `1,558` enumerated eligible candidates (`0` semantic duplicates).
  - `1,558` attempted dual-solver & bundle validations (`0` validation failures).
  - `1,258` eligible but unselected candidates (held out strictly by deterministic balanced `300`-task quota selection, **never** counted as validation failures).
  - `300` accepted & exported benchmark tasks (`300 / 300` independently re-validated).
