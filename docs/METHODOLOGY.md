# FlowTrace AI — Benchmark Methodology & Formal Reasoning Semantics

## 1. Research Objective

Frontier multimodal models often succeed on static benchmarks through superficial label matching or linguistic priors rather than genuine structural and causal visual understanding. FlowTrace AI evaluates whether models actually parse:
- Component identity and operating state (`on`/`off`, `open`/`closed`, `active`/`blocked`, `empty`/`full`/`isolated`/`fault`).
- Directed topology and directional check-valve constraints.
- Multi-hop flow reachability and isolation behavior.
- State-dependent counterfactual shifts across visually paired diagrams.

## 2. Formal Simplified Industrial Reasoning Rules

FlowTrace models **simplified directed connectivity reasoning**, not physical hydraulic simulation (no pressure head, flow rate, valve Cv, cavitation, or fluid compressibility). All reference answers are derived deterministically from two graph projections of a `SceneGraph`:

### 2.1 Physical Graph ($G_{\text{phys}}$)
- **Vertices ($V$)**: Every `Component` in `scene.components`.
- **Directed Edges ($E_{\text{phys}}$)**: Every `Connection` in `scene.connections`, oriented strictly from `source_id` to `target_id`.
- **Non-crossing rule**: Visual pipeline crossings rendered with a bridge hop (`⌒`) and no `junction` symbol do **not** create vertices or edges.
- **Directionality**: Traversal in both physical and operational modes strictly follows directed edges (`source_id -> target_id`). Reverse traversal against an arrow is forbidden.

### 2.2 Operational Graph ($G_{\text{op}}$)
A component $v \in V$ permits traversal (**is operational**) if and only if its depicted operating state matches its flow-permitting state:

| Component Type | Flow-Permitting State | Blocking States | Traversal Semantics |
| :--- | :--- | :--- | :--- |
| `source_tank` | `active` | `empty`, `isolated` | Designated supply origin when `active`. |
| `destination_tank` | `active` | `full`, `isolated` | Designated sink/terminal when `active`. |
| `pump` | `on` | `off`, `fault` | Permits forward traversal only when `on`. |
| `valve` | `open` | `closed`, `fault` | Permits traversal only when `open`. |
| `check_valve` | `active` | `blocked` | Permits traversal strictly along depicted forward arrow direction. |
| `junction` | `active` | `blocked` | Permits traversal across depicted connected incoming/outgoing pipes. |
| `filter` | `active` | `blocked` | Permits traversal when `active`; blocks when `blocked` (clogged). |

A directed edge $e = (u, v) \in E_{\text{phys}}$ belongs to $E_{\text{op}}$ if and only if:
1. `e.state == "open"`,
2. $u$ is operational, and
3. $v$ is operational.

### 2.3 Path, Cycle, and Cost Semantics
- **Hop count cost**: Path length is measured strictly by the number of directed pipeline connections (edges) traversed, not pixel distance.
- **Simple paths**: Multi-hop and alternative-route queries consider simple directed paths (no repeated vertices), ensuring directed recirculation cycles cannot cause infinite traversal.
- **Unreachable result**: When no valid directed path exists from `source` to `target`, hop-count queries return the explicit sentinel `"UNREACHABLE"`.

## 3. Visual Question Families (Phase 03)

| Question Family | Reasoning Target | Graph Mode | Answer Type |
| :--- | :--- | :--- | :--- |
| `component_counting` | Counting components by type (and optional state) | Scene | `integer` |
| `state_recognition` | Identifying depicted state of a target component | Scene | `categorical` |
| `direct_connectivity` | Immediate upstream or downstream neighbors | Physical | `component_set` |
| `physical_reachability` | Destination tanks reachable ignoring states | Physical | `component_set` |
| `operational_reachability` | Destination tanks reachable under depicted states | Operational | `component_set` |
| `multi_hop_path` | Minimum operational edge count (or `"UNREACHABLE"`) | Operational | `hop_count` |
| `alternative_routing` | Existence of $\ge 2$ distinct operational simple paths | Operational | `boolean` |
| `critical_component` | Open valves / active pumps whose failure blocks reachability | Operational | `component_set` |
| `directed_cycle_detection` | Presence of $\ge 1$ directed cycle | Physical / Operational | `boolean` |
| `upstream_dependency` | Source tanks capable of supplying a destination tank | Operational | `component_set` |
| `unique_shortest_path` | Ordered component sequence when shortest path is unique | Operational | `component_path` |

## 4. Reasoning Depth & Complexity Metadata

Task-level complexity metadata records structural proxies (minimum relevant path length, branch count, state-dependent component count, bounded alternative path count, relevant vs. distractor component counts, and cycle presence). These are **reproducible structural proxies**, not empirically calibrated human or model cognitive difficulty scores.

## 5. Counterfactual Twin Engine & Evaluation Metrics (Implemented Phase 04–05)

### 5.1 Paired Experimental Design
Starting from validated Phase 03 scenes and tasks, `flowtrace.counterfactual` constructs controlled counterfactual and appearance twin pairs where the question wording and `QuestionSpec` remain identical and component coordinates/routes remain layout-invariant:

1. **Category A — Answer-Changing Semantic Interventions (`answer_changing_semantic`, ~50% target)**:
   - Applies exactly one targeted scene modification (`valve_state`, `pump_state`, `bypass_availability`, or `direction_reversal`) that alters the independently recomputed reference answer (`expected_answer_relationship = "changed"`).
2. **Category B — Answer-Preserving Semantic Interventions (`answer_preserving_semantic`, ~20% target)**:
   - Applies exactly one real semantic modification in a part of the system that does **not** alter the reference answer for the paired question (e.g., modifying an isolated branch component or changing operating state under a `physical_reachability` query), testing over-sensitivity and shortcut guessing (`expected_answer_relationship = "preserved"`).
3. **Category C — Layout-Invariant Appearance Perturbations (`appearance_only`, ~30% target)**:
   - Zero scene-graph semantic mutations; varies only visual presentation (`theme_monochrome`, `theme_blueprint`, `stroke_weight`, `font_scale`) while holding component coordinates, pipe routes, and states fixed (`expected_answer_relationship = "preserved"`).

### 5.2 Counterfactual & Robustness Metrics (`flowtrace.evaluation.metrics`)
Pure offline metric functions (`compute_pair_evaluation_metrics`) compute exact `MetricRatio` counts (`None` when a denominator is zero; never silently fabricating `0.0`):
- **Baseline Accuracy**: Accuracy across unique evaluated original tasks (`original_task_id`).
- **Semantic Twin Accuracy**: Accuracy on the twin item of Category A pairs.
- **Joint Pair Accuracy**: Fraction of semantic pairs (Category A + B) where both original and twin answers are correct.
- **Conditional Counterfactual Accuracy**: Accuracy on the twin item of Category A pairs *given* the original item was answered correctly.
- **Appearance Robustness**: Exact answer consistency between original and twin on Category C pairs where both predictions are valid.
- **Answer-Preserving Consistency**: Exact answer consistency between original and twin on Category B pairs (reported separately from correctness so consistently wrong answers remain transparent).
- **Semantic Answer-Change Rate / Correct-Change Rate**: Fraction of Category A pairs where the model updated its answer, and fraction where it updated to the new reference answer.

*Implemented Phase 06 Execution & Ablation Protocol (`flowtrace.evaluation`):*
- **Stateless Task Isolation**: Every task is evaluated independently from a sanitized `ModelFacingTask` containing only task ID, PNG image (only in `image` mode), question text, benchmark connectivity rules, and strict JSON output instructions (`prompt_version = "flowtrace_eval_v1.0"`). Reference answers, scene graphs, pair IDs, and intervention metadata are never exposed.
- **Image-Enabled vs. Question-Only Ablation**: Matched task sets are evaluated across both `image` and `question_only` modes using the identical model configuration and seeded stratified sampling (`balanced` or `proportional`), reporting visual grounding gain in percentage points (`image_acc - question_only_acc`) alongside incomplete/error counts.
- **Clustered Uncertainty Estimation**: For samples with at least 5 independent clusters, accuracy and grounding-gain 95% confidence intervals are estimated via deterministic seeded cluster bootstrap over scenes (for single-task runs) or pairs (for counterfactual twin runs), avoiding invalid independence assumptions across repeated scenes.
- **Deterministic Failure Fingerprinting (`flowtrace.evaluation.failures`)**: Categorizes errors deterministically from observed response patterns and task/pair metadata (including `counterfactual_answer_persistence`, `appearance_sensitivity`, `invalid_response_format`, `execution_failure`, and task-family error classes) without claiming visibility into internal model reasoning.
- **Strict Live vs. Mock Separation**: Every live evaluation requires explicit user invocation, request budget limits, and configured provider credentials; mock runs are permanently tagged `MOCK` in SQLite and report headers and never mixed into frontier rankings.

## 6. Non-Goals and Limitations

- FlowTrace does **not** simulate Navier-Stokes equations, pressure drops, head loss, cavitation, or PLC control logic.
- No LLM or external API is ever used to compute or judge ground-truth answers.
