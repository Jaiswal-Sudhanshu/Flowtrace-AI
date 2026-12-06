# FlowTrace AI — Hackathon Presentation Deck (10 Slides)

*Source of truth: [`submission/FINAL_FACTS.json`](FINAL_FACTS.json)*

---

## Slide 1: FlowTrace AI
- **Title**: FlowTrace AI — *Seeing is not understanding.*
- **Subtitle**: Automated Visual Task Factory for Industrial Diagram Reasoning
- **Track**: Innodata AI Hackathon — Track 2: Visual Problem & Model Evaluation
- **One-line Pitch**: Deterministic procedural schematics, dual zero-LLM solvers, and layout-invariant counterfactual twins that reveal whether multimodal AI reads operating state or just guesses.

---

## Slide 2: The Problem
- **Why Schematic Interpretation Matters**:
  - In plant diagnostics and piping troubleshooting, reading a single closed valve, off pump, non-connecting pipe crossing, or reversed check valve flips downstream flow reachability.
  - Static VQA datasets let models succeed via label matching or priors without proving causal visual comprehension.
- **Visual Anchor**: `submission/sample_outputs/benchmark_scene_000001.png` (`bypass`, 7 components, 7 edges).
- **Scope Clarity**: Simplified directed connectivity reasoning benchmark—not a real hydraulic simulator or certified industrial safety system.

---

## Slide 3: Our Solution — Automated Visual Task Factory
- **End-to-End Deterministic Pipeline** (zero LLM involvement in ground truth):
  `Seeded SeedContext` → `Procedural Graph & Orthogonal A* Layout` → `SVG/PNG Renderer` → `11 Question Families` → `Dual Solvers (NetworkX + Native Python)` → `Leakage-Free Model Export` → `Counterfactual Twin Engine` → `Mutation Lab` → `Evaluation & Dashboard`.
- **Reproducible by Design**: Re-running seed `42` reproduces identical `tasks.jsonl` (`a907bb2f...`) and `model_tasks.jsonl` (`d097a6a4...`) SHA-256 checksums.

---

## Slide 4: Meaningful Visual Diversity
- **30 Unique Source Scenes (`ds_b0c206b6a40c`)** → **300 Benchmark Tasks (`bmk_29aaaa2aa774`)** across:
  - **6 Topology Families**: `linear`, `parallel_branching`, `bypass`, `converging`, `multi_stage`, `recirculation`.
  - **5 Structural Difficulty Levels (`L1`–`L5`)**: scaling node counts (avg `19.13` nodes, `18.77` edges), branch density, blocking states, and crossings.
  - **11 Reasoning Families**: counting, state recognition, direct connectivity, physical/operational reachability, multi-hop hops, alternative routes, critical components, directed cycles, upstream dependency, unique shortest path.
  - **3 Visual Themes**: `engineering`, `monochrome`, `blueprint` (`submission/sample_outputs/theme_monochrome_sample.png`, `theme_blueprint_sample.png`).

---

## Slide 5: Independently Verified Ground Truth
- **Two Separate Deterministic Implementations**:
  1. `NetworkXSolver`: Uses NetworkX directed graphs (`G_phys`, `G_op`).
  2. `NativePythonSolver`: Pure Python (`collections.deque` BFS, bounded DFS, 3-color cycle detection) with **zero NetworkX imports** and no shared graph helpers.
- **Concrete Verified Task (`ft_e508ccaa95c8e6`, L2 `converging`)**:
  - *Question*: "Which currently ON pumps would individually make destination tank T03 unreachable from source tank T01 if turned OFF?"
  - `networkx_primary`: `["P01"]` | `native_python_secondary`: `["P01"]`.
- **Measured Consensus**: **`1,558 / 1,558` (`100.0%`)** pre-selection pool and **`300 / 300` (`100.0%`)** exported tasks (`0` disagreements).

---

## Slide 6: Signature Innovation — Counterfactual Twin Engine
- **100 Validated Layout-Invariant Pairs (`twins_ffaf547f9d0c`)**:
  - **50 Answer-Changing Semantic (Cat A)**: Single targeted edit flips ground truth.
  - **20 Answer-Preserving Controls (Cat B)**: Single unrelated semantic edit preserves ground truth (catches blind change guessing).
  - **30 Appearance-Only Twins (Cat C)**: Theme, stroke, or font scaling preserves ground truth (`0` semantic edits).
- **Real Example (`ftp_60f13e6703884b`, bypass L2)**:
  - **Intervention**: `V02` toggled `open` → `closed` (`2,220` pixels changed = `0.324%`, `0.0%` outside target region).
  - **Verified Answer Shift**: `5` hops → `"UNREACHABLE"`.
- **Visuals**: `sample_twin_original.png`, `sample_twin_modified.png`, `sample_twin_diff_mask.png`.

---

## Slide 7: Validation Laboratory & Candidate Accounting
- **Mutation Testing (`reports/final_mutation_report.json`)**:
  - **`69`** controlled experiments injecting bugs into ground truth (`13`), graphs (`15` + `2` equivalent), renders (`12`), twin invariants (`12`), and patched solvers (`5`), plus **`10` valid controls**.
  - **Mutation Score**: **`57 / 57` (`1.0000` / `100.0%`)** applicable faults killed, **`0` survived**, **`0 / 10` (`0.0%`)** valid-control false rejections.
- **Reconciled Task Funnel (`bmk_29aaaa2aa774`)**:
  - `826` pre-enum structural ineligible → `1,558` enumerated → `0` duplicates → `1,558` validated (`0` failures) → `1,258` eligible unselected (balanced sampling) → `300` accepted.

---

## Slide 8: Frontier Model Evaluation (Honest Evidence Only)
- **Live Smoke Evaluation (`exp_708d813ce451`, `gemini-3.5-flash-lite`, `n=5` image)**:
  - **`5 / 5`** completed (`0` JSON errors, `0` API failures, mean latency `2,908.3 ms`, `6,598` in / `61` out tokens).
  - **Smoke Accuracy**: **`80.0%` (`4 / 5`)** (`component_counting`, `state_recognition`, `operational_reachability`, `alternative_routing` passed; failed `multi_hop_path` `ft_2028a84ddcad62`: predicted `7` vs. reference `5`).
- **Transparent Status & Controls**:
  - Mock runs (`mock_93b073dd4329`, `mock_775dbe689701`) strictly isolated from live scores.
  - `gemini-2.5-flash` returned HTTP `404` (retired); `claude-sonnet-4-20250514` returned HTTP `403` (token access); Stage B (`40` calls) & Stage C (`27` calls) dry-runs ready upon authorization.

---

## Slide 9: Working Full-Stack Application
- **FastAPI Backend + Carbon-Graphite React Research UI** (`94/94` tests passing, clean Vite production build):
  1. **Research Overview**: Real metrics, reconciled accounting, clickable 6-stage pipeline.
  2. **Dataset Explorer**: Paginated search/filtering across 300 tasks, SVG/PNG zoom, and *Reveal Answer* dual-solver proof.
  3. **Counterfactual Twin Lab + Deterministic Playground**: Side-by-side diffs, red pixel masks, and live zero-LLM valve/pump toggle simulation.
  4. **Model Evaluation & Validation Lab**: Live vs. Mock separation, failure case explorer, and downloadable CSV/JSON/MD reports.
- **Visuals**: Refer to `submission/screenshots/README.md` (note: local automated DOM capture blocked by `DevToolsActivePort`; rendered asset samples verified via HTTP).

---

## Slide 10: Impact, Reproducibility & Conclusion
- **One-Command Judge Verification (Offline, Zero API Keys)**:
  - `python -m flowtrace reproduce --profile quick --seed 42`
  - `docker compose up --build` (multi-stage non-root container on `:8000`; Compose config validated, daemon unavailable on build host).
- **Takeaway**: FlowTrace AI delivers a self-validating (`1.0000` mutation score), leak-free benchmark for evaluating genuine visual state understanding in industrial connectivity diagrams.
