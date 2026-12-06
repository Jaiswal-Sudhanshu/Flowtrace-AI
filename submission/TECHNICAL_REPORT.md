# FlowTrace AI — Technical Report

> **Seeing is not understanding.**
> *Innodata AI Hackathon — Track 2: Visual Problem & Model Evaluation*
> Single source of truth: [`submission/FINAL_FACTS.json`](FINAL_FACTS.json)

---

## 1. Executive Summary

Multimodal foundation models increasingly pass visual question answering benchmarks by exploiting label heuristics, shortcut counting, and linguistic priors without verifying whether visual systems remain operationally coherent. **FlowTrace AI** addresses this evaluation gap with an automated, deterministic visual task factory for simplified industrial process connectivity reasoning.

Starting from an explicit seed and declarative YAML/environment configuration, FlowTrace synthesizes valid industrial pipeline graphs across 6 topology families and 5 difficulty levels, renders monochrome-safe vector diagrams (SVG) and PNG images, generates structured questions across 11 reasoning families, computes independently verified ground truth via **two independent non-LLM solvers** (`NetworkXSolver` and zero-NetworkX `NativePythonSolver`), and constructs **100 layout-invariant counterfactual twins** distinguishing genuine causal visual understanding from surface guessing.

Key verified facts from [`FINAL_FACTS.json`](FINAL_FACTS.json):
- **30** unique source scenes (`ds_b0c206b6a40c`) producing **300** accepted benchmark tasks (`bmk_29aaaa2aa774`) across **11** reasoning families from **1,558** enumerated eligible candidates (`0` semantic duplicates, `0` validation failures, `1,258` eligible unselected by balanced sampling).
- **1,558 / 1,558 (`100.0%`)** pre-selection dual-solver consensus and **300 / 300 (`100.0%`)** post-export validation agreement.
- **100 / 100** validated counterfactual twin pairs (`twins_ffaf547f9d0c`: `50` answer-changing semantic, `20` answer-preserving semantic controls, `30` appearance-only).
- **1.0000 (`57 / 57`)** mutation detection score across 69 fault-injection experiments (`2` equivalent, `0 / 10` valid-control false rejections).
- **Live Model Smoke Evaluation (`exp_708d813ce451`)**: `gemini-3.5-flash-lite` completed `5 / 5` image requests cleanly with **`80.0%` (`4/5`)** accuracy, failing on `multi_hop_path` task `ft_2028a84ddcad62` (predicted `7` vs. reference `5`).
- **94 / 94** backend tests passing (`pytest -q`), strict Ruff compliance, verified production Vite frontend bundle, and multi-stage Docker packaging.

---

## 2. Problem Statement

Industrial P&ID schematics, plant flow diagrams, and maintenance troubleshooting schematics encode system state through small spatial details:
1. **Directional flow arrows** (which path fluid/flow can traverse and which check valves enforce one-way routing).
2. **Component operating states** (an `open` vs. `closed` isolation valve, an `on` vs. `off` pump, an `active` vs. `blocked` filter/check-valve).
3. **Non-connecting crossings** (bridge-arc pipe hops `⌒` that pass visually without intersecting, distinct from `junction` nodes).
4. **Multi-step operational reachability** (identifying redundant bypass routes, single points of failure, or shortest active hop counts).

Misreading a single closed valve or off pump reverses reachability and isolation answers completely. Existing static datasets often allow models to guess plausible answers from frequency priors or OCR tokens because test items are never paired with controlled visual interventions.

> **Important Scope Disclaimer:** FlowTrace AI models **simplified directed graph connectivity** using discrete component states. It is **not** a physical fluid/hydraulic simulator (no pressure head, volumetric flow, Cv curves, or thermodynamics) and **not** a certified industrial safety control system.

---

## 3. Proposed Solution

FlowTrace AI replaces manual static annotation with an **automated, reproducible visual task factory**:
- **Determinism Without Global RNG Mutation**: `SeedContext` derives isolated child seeds via SHA-256 (`derive_seed`) for both Python (`random.Random`) and NumPy (`numpy.random.Generator`).
- **Zero-LLM Ground Truth**: Answers are never generated or judged by an LLM. Every scene, question, answer, and counterfactual pair is deterministically computed and cross-checked by independent graph implementations.
- **Zero Information Leakage**: Models receive only sanitized `ModelFacingTask` payloads (`task_id`, opaque image hash path `images/img_<hex>.png`, question text, answer type, and strict JSON rules), excluding `scene_id`, `reference_answer`, `pair_id`, `pair_category`, and `intervention_operator`.

---

## 4. System Architecture

```text
Seed + YAML/Env Config (flowtrace.seed, flowtrace.config)
  └─> Procedural Topology Generator & Obstacle-Aware Orthogonal A* Router (flowtrace.generator)
        └─> Programmatic SVG Symbol Synthesizer & resvg-py/Pillow PNG Rasterizer (flowtrace.renderer)
              └─> Automated Scene & Render Validation Gate (scene_validator)
                    ├─> Visual Question Factory (flowtrace.tasks: 11 reasoning families)
                    │     ├─> Primary Solver: NetworkXSolver (DiGraph)
                    │     └─> Secondary Solver: NativePythonSolver (zero NetworkX imports)
                    │           └─> Audited Benchmark Export (tasks.jsonl + leakage-free model_tasks.jsonl)
                    ├─> Counterfactual Twin Engine (Cat A / Cat B / Cat C + NumPy visual diff masks)
                    │     └─> Mutation Validation Laboratory (69 fault & valid-control tests)
                    └─> Multimodal Evaluation Harness & SQLite Provenance (experiments/flowtrace.db)
                          └─> FastAPI Backend + React Research Dashboard (6 interactive views + Playground)
```

---

## 5. Synthetic Image Generation

### 5.1 Topology Families & Structural Difficulty (`L1`–`L5`)
In `datasets/phase02_demo` (`ds_b0c206b6a40c`, master seed `42`), FlowTrace generated **30** validated scenes (`0` rejected generation attempts, averaging **`19.13` components** and **`18.77` directed edges**):
- **6 Topologies (`5` scenes each)**: `linear`, `parallel_branching`, `bypass`, `converging`, `multi_stage`, `recirculation`.
- **5 Difficulty Levels (`6` scenes each)**: `L1` through `L5`, scaling node count, branch depth, blocking valves/pumps, pipe crossings, and distractor components.

### 5.2 Visual Layout & Rendering Challenges
- **Grid Placement & Orthogonal A\* Routing (`flowtrace.generator.layout`)**: Components occupy deterministic grid coordinates (`1296×528` up to `1920×848` px), and pipelines route orthogonally around component obstacles, emitting explicit bridge arcs (`⌒`) at non-junction intersections rather than ambiguous overlaps.
- **Monochrome-Safe Semantics (`flowtrace.renderer`)**: All states remain legible even without color across three themes (`engineering`, `monochrome`, `blueprint` demonstrated in `datasets/phase02_themes`): valves encode `open` vs. solid/barred `closed` vs. fault markers, pumps display run/stop/fault emblems, and directional flow arrows/check valves clearly specify orientation.

---

## 6. Ground Truth Generation

Every `SceneGraph` induces two distinct directed graphs:
1. **Physical Graph ($G_{\text{phys}}$)**: Vertices are all components; directed edges strictly follow `source_id -> target_id` regardless of operating state. Bridge crossings never add edges.
2. **Operational Graph ($G_{\text{op}}$)**: Edge $e=(u,v)$ permits flow if and only if `e.state == "open"`, $u$ is in its permitting state (`source_tank`/`destination_tank`/`check_valve`/`junction`/`filter`: `active`; `pump`: `on`; `valve`: `open`), and $v$ is in its permitting state. Path queries require simple paths (no repeated vertices) and emit `"UNREACHABLE"` when no valid path exists.

### Dual Independent Solver Verification
- **Primary Solver (`flowtrace.reasoning.primary_solver.NetworkXSolver`)**: Uses NetworkX `DiGraph` traversal primitives (`has_path`, `shortest_path_length`, `all_simple_paths`, `is_directed_acyclic_graph`).
- **Secondary Solver (`flowtrace.reasoning.secondary_solver.NativePythonSolver`)**: Pure Python implementation with **zero NetworkX imports** and no shared graph-building helpers, using explicit adjacency lists, `collections.deque` BFS, level-DAG counting, and 3-color cycle DFS.
- **Deterministic Answer Checking**: Answers normalize types explicitly (`bool` separated from `int`, case-normalized categorical labels, order-invariant sorted sets for `component_set`, ordered lists for `component_path`, integer vs. `"UNREACHABLE"` for `hop_count`).
- **Measured Consensus**: Pre-selection candidate pool agreement is **`1,558 / 1,558` (`100.0%`)**, and exported benchmark agreement is **`300 / 300` (`100.0%`, `0` disagreements)**. Example (`task_critical_component_sample.json`, `ft_e508ccaa95c8e6`): both solvers independently derive `["P01"]` on converging scene `scene_65b2cf5a6200` (reasoning depth `6`).

---

## 7. Counterfactual Twin Engine

To separate superficial guessing from genuine state comprehension, `flowtrace.counterfactual` generates layout-invariant twin pairs (`twins_ffaf547f9d0c`, **`100`** accepted pairs across `24` unique source scenes from `856` attempted interventions and `26` solver-ineligible twin rejections):

1. **Category A — Answer-Changing Semantic (`50` pairs)**: Applies one minimal structural/state intervention (`valve_state`: `19`, `pump_state`: `19`, `bypass_availability`: `14` total semantic bypass ops, `direction_reversal`: `18`) that flips the dual-solver answer.
   - *Verified example (`ftp_60f13e6703884b`, bypass L2)*: Closing bypass valve `V02` (`"open"` → `"closed"`, `2,220` changed pixels = `0.3244%`, `0.0` unintended diff outside target region) transforms the `multi_hop_path` reference answer from `5` to `"UNREACHABLE"`.
2. **Category B — Answer-Preserving Semantic Controls (`20` pairs)**: Applies one genuine semantic change in an unrelated branch or on a state-invariant physical query to catch models that change answers blindly when spotting *any* pixel difference.
   - *Verified example (`ftp_81e49cdaa7131e`, multi_stage L4)*: Closing `V03` (`2,253` pixels changed = `0.1384%`) under a `physical_reachability` query keeps the verified answer unchanged at `["T04", "T05", "T06"]`.
3. **Category C — Appearance-Only Twins (`30` pairs)**: Zero semantic graph edits (`semantic_difference_count == 0`); mutates `font_scale` (`8`), `stroke_weight` (`8`), `theme_blueprint` (`7`), or `theme_monochrome` (`7`), requiring answer preservation.
   - *Verified example (`ftp_84615b8b77f804`)*: Scaling `font_size` from `10.5` to `11.6` changes `3,801` pixels (`0.5555%`) while preserving `multi_hop_path = 5`.

---

## 8. Accuracy, Candidate Accounting & Validation

### 8.1 Reconciled Candidate Accounting (`bmk_29aaaa2aa774`)
Previous summaries displaying `"1,558 candidates / 300 accepted / 0 rejected"` left unselected candidates ambiguous. FlowTrace Phase 08–09 accounts explicitly for every slot:
1. **Pre-enumeration structural ineligible slots**: `826` (omitted before spec compilation because topology didn't satisfy eligibility, e.g., physically unreachable `(src, dst)` pairs, `< 2` simple routes for `alternative_routing`, non-unique shortest paths, single-source `upstream_dependency`).
2. **Enumerated eligible candidates**: `1,558`.
3. **Duplicate candidates**: `0` (semantic fingerprint deduplication).
4. **Attempted dual-solver & bundle validations**: `1,558`.
5. **Validation / solver failures**: `0`.
6. **Eligible but unselected candidates**: `1,258` (`1,558 - 300`, held out solely by deterministic balanced quota selection — **never** classified as validation rejections).
7. **Accepted benchmark tasks**: `300` (each re-validated independently via `validate-tasks`: `300 / 300` valid, `0` invalid, `0.52s`).

### 8.2 Why Solver Agreement Alone Is Insufficient & Mutation Validation
Two solvers operating on the same `SceneGraph` could still agree on a broken diagram if SVG rendering omitted a label, rendered a valve upside down, broke pixel bounds, or if `model_tasks.jsonl` leaked ground truth. Therefore FlowTrace validates **scene integrity, SVG DOM IDs, Pillow PNG variance, layout invariance, pixel diff bounding boxes, and leakage isolation**, and verifies its own validators via `flowtrace mutation-test` ([final_mutation_report.json](validation/final_mutation_report.json)):

| Mutation Category | Applicable / Equivalent / Control | Killed | Survived | Score / Rate |
| :--- | :---: | :---: | :---: | :---: |
| `ground_truth` (flipped bools, wrong ints/sets/sentinels) | `13` applicable | `13` | `0` | `100.0%` |
| `graph` (broken edges, self-loops, disconnected, cycles) | `15` applicable, `2` equivalent | `15` | `0` | `100.0%` |
| `rendering` (missing labels/arrows, state mismatch, blank PNG) | `12` applicable | `12` | `0` | `100.0%` |
| `twin_integrity` (double edits, pos shift, unchanged PNG) | `12` applicable | `12` | `0` | `100.0%` |
| `solver` (patched bugs ignoring valve/pump/check-valve) | `5` applicable | `5` | `0` | `100.0%` |
| `control` (valid unmodified Category A/B/C pairs) | `10` valid controls | `10` accepted | `0` false rej | `0.0000` FPR |
| **Total (`69` experiments, `0` execution errors)** | **`57` applicable + `2` eq + `10` ctrl** | **`57 / 57`** | **`0`** | **`1.0000`** |

---

## 9. Meaningful Variation

FlowTrace distinguishes **semantic diversity** (topology, state transitions, reasoning operator) from **appearance perturbation** (`theme`, `stroke_weight`, `font_scale`):
- **11 Question Families (`bmk_29aaaa2aa774`)**: `component_counting` (`44`), `direct_connectivity` (`44`), `physical_reachability` (`44`), `state_recognition` (`43`), `multi_hop_path` (`39`), `critical_component` (`23`), `operational_reachability` (`22`), `directed_cycle_detection` (`15`), `unique_shortest_path` (`12`), `alternative_routing` (`8`), `upstream_dependency` (`6`).
- **6 Topologies**: `converging` (`65`), `bypass` (`59`), `multi_stage` (`55`), `recirculation` (`55`), `parallel_branching` (`39`), `linear` (`27`).
- **5 Structural Difficulty Levels**: `L1` (`39`), `L2` (`55`), `L3` (`50`), `L4` (`71`), `L5` (`85`).

---

## 10. Model Evaluation

### 10.1 Experimental Protocol
- **Strict Isolation**: Each call formats a single `ModelFacingTask` (`prompt_version = "flowtrace_eval_v1.0"`, hash `2b951a410e837c3a`). Raw responses are parsed strictly (`{"answer": ...}` JSON or outer markdown fence) without brittle prose heuristics.
- **Strict Live vs. Mock Separation**: `MockProvider` checks (`mock_93b073dd4329`, `mock_775dbe689701`) validate pipeline execution, SQLite persistence, and schema exports; they are never presented as AI performance evidence.

### 10.2 Genuine Live Results & Observed Limitations
1. **Gemini Live Stage A Smoke Evaluation (`exp_708d813ce451`, `gemini-3.5-flash-lite`, `seed=42`, `image` mode)**:
   - **Scope**: Budget-limited `n=5` smoke test spanning 5 reasoning families (`operational_reachability`, `multi_hop_path`, `alternative_routing`, `state_recognition`, `component_counting`).
   - **Completion**: **`5 / 5` (`100.0%`)**, `0` invalid format responses, `0` API errors, mean latency **`2,908.3 ms`**, **`6,598` input tokens**, **`61` output tokens**, cost `unknown`.
   - **Observed Accuracy**: **`80.0%` (`4 / 5`)** (`1.0` macro over 4 families, `0.0` on `multi_hop_path`).
   - **Representative Failure (`ft_2028a84ddcad62`, `multi_hop_path`, L1 `bypass`)**: Asked for the minimum operational pipeline connections from `T01` to `T02` on `scene_000001.png` (`reference_answer = 5`), the model output `{"answer": 7}` (`multi_hop_path_error`). Because this is a small `n=5` image-only smoke test, question-only ablation, visual grounding gain, and counterfactual twin metrics were **not yet executed** (`None`).
2. **Blocked Live Probes**:
   - `gemini-2.5-flash` (`exp_65c4ee542078`): HTTP `404 NOT_FOUND` (retired for new API keys; Google recommended `gemini-3.5-flash-lite`).
   - Anthropic `claude-sonnet-4-20250514` (`exp_58b2a390dff0`): HTTP `403 PermissionDeniedError` on configured token.
   - OpenAI: `OPENAI_API_KEY` not configured.
3. **Authorized Follow-up Readiness**: `--dry-run` plans are pre-verified for Stage B (`20` tasks × 2 modes = `40` requests) and Stage C (`15` counterfactual twin pairs = `27` deduplicated requests) upon explicit approval.

---

## 11. Engineering Implementation

- **Backend (`src/flowtrace/`, Python `>= 3.11`, verified on `3.14.5` & CI `3.11`/`3.12`)**: Pydantic v2 schemas, Typer CLI (20 commands including `reproduce`), NetworkX, NumPy, Pillow, `resvg-py`, Google GenAI / Anthropic / OpenAI official SDKs, SQLite (`experiments/flowtrace.db` with WAL & unique resume constraints), FastAPI + Uvicorn (serving read-only APIs, deterministic zero-LLM playground `/api/playground/simulate`, and static built frontend).
- **Frontend (`frontend/`)**: React 19, TypeScript, Vite `6.4.6`, Tailwind CSS `3.4.17`, Recharts, Lucide React — styled in a neutral carbon-graphite (`#0A0A0B`) & muted periwinkle (`#818CF8`) palette across 6 dashboard modules.
- **Reproducibility & Security**: Deterministic SHA-256 `SeedContext`, dataset manifest SHA-256 verification, `.gitignore` + `.dockerignore` credential exclusion, IPv4-bound `httpx.Client` for reliable Windows/container GenAI calls, and multi-stage non-root Docker packaging.

---

## 12. Practical Impact

FlowTrace provides immediate utility for:
1. **Multimodal Model Quality Assurance**: Identifying regressions in fine-grained schematic reading, state tracking, and directional routing via counterfactual sensitivity metrics before deploying vision models into engineering workflows.
2. **Controlled Synthetic Stress Testing**: Isolating whether an accuracy drop stems from visual appearance shift (Category C), state-ignorant over-reliance on physical topology (Category A), or visual-change over-sensitivity (Category B).
3. **Planned Future Extensions (Not Yet Implemented)**: Larger cross-model Stage B/C benchmarks, multi-page schematic assemblies, ANSI/ISO P&ID symbol packs, and automated Playwright visual regression tests in CI.

---

## 13. Limitations

See [`submission/KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md) for full disclosures:
- Simplified directed connectivity reasoning (non-hydraulic, non-certified).
- Structural complexity/difficulty scores (`L1`–`L5`) are deterministic graph proxies rather than empirically calibrated human cognitive ratings.
- Limited live model sample (`n=5` Gemini smoke run; Stage B/C pending authorization; Anthropic HTTP `403`; OpenAI unset).
- Local Windows Docker Desktop daemon (`dockerDesktopLinuxEngine`) and headless Chrome `DevToolsActivePort` were unavailable during final packaging checks, so container execution and automated browser DOM screenshots were not executed on this machine.

---

## 14. Reproduction Instructions

```bash
# 1. Install
python -m pip install -e ".[dev]"

# 2. One-command quick offline demo (12 scenes, 60 tasks, 20 twins, mutation-test, mock reports)
python -m flowtrace reproduce --profile quick --seed 42 --output artifacts/repro_quick --overwrite

# 3. Full submitted benchmark generation & validation
python -m flowtrace generate-scenes --count 30 --seed 42 --difficulty mixed --output datasets/phase02_demo --contact-sheet --overwrite
python -m flowtrace generate-tasks --scenes datasets/phase02_demo --count 300 --seed 42 --output datasets/phase03_benchmark --overwrite
python -m flowtrace validate-tasks --dataset datasets/phase03_benchmark
python -m flowtrace generate-twins --dataset datasets/phase03_benchmark --count 100 --seed 42 --output datasets/phase04_twins --overwrite
python -m flowtrace validate-twins --dataset datasets/phase04_twins
python -m flowtrace mutation-test --dataset datasets/phase04_twins --output reports/final_mutation_report.json

# 4. Run tests, build UI, launch dashboard (no API keys required)
python -m pytest -q
cd frontend && npm ci && npm run build && cd ..
python -m uvicorn flowtrace.api.app:app --host 127.0.0.1 --port 8000

# 5. Docker Compose single-command launch (requires running Docker daemon)
docker compose up --build
```

---

## 15. Conclusion

FlowTrace AI demonstrates an end-to-end, leak-free, self-validating visual task factory grounded in dual independent deterministic solvers (`100.0%` agreement across `1,558` candidates and `300` exported tasks), layout-invariant counterfactual pairs (`100/100` valid), and a verified **`1.0000` (`57/57`)** mutation detection suite with `0/10` control false rejections—alongside an operational live Gemini adapter (`gemini-3.5-flash-lite`, `5/5` completed smoke test) and full-stack research dashboard ready for independent judge verification.
