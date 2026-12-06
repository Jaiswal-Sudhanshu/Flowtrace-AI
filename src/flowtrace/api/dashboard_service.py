"""Read-only dashboard aggregation, safe artifact lookup, and deterministic playground helpers."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel

from flowtrace.config import FlowTraceConfig, get_provider_credential_status
from flowtrace.counterfactual.operators import (
    InterventionError,
    apply_pump_state_intervention,
    apply_valve_state_intervention,
)
from flowtrace.evaluation.failures import derive_pair_outcome_rows
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.reasoning.primary_solver import NetworkXSolver
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.schemas.counterfactual import (
    CounterfactualPairRecord,
    InterventionOperator,
    PairCategory,
    TwinDatasetManifest,
)
from flowtrace.schemas.evaluation import (
    EvaluationMode,
    ExecutionKind,
)
from flowtrace.schemas.generation import DatasetManifest
from flowtrace.schemas.mutation import MutationCategory, MutationReport
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    CandidateAccounting,
    QuestionFamily,
    QuestionSpec,
    SolverResult,
    TaskComplexityMetadata,
    TaskDatasetManifest,
)
from flowtrace.schemas.scene import ComponentState, ComponentType, SceneGraph
from flowtrace.schemas.task import AnswerType, ValidationStatus, compare_answers

_ALLOWED_ARTIFACT_DIRS = frozenset({"images", "audit", "scenes"})
_ALLOWED_IMAGE_SUFFIXES = frozenset({".png", ".svg"})
_ALLOWED_REPORT_FILES = frozenset(
    {
        "experiment_summary.json",
        "task_results.csv",
        "model_comparison.csv",
        "question_family_metrics.csv",
        "question_family_metrics.json",
        "difficulty_metrics.csv",
        "difficulty_metrics.json",
        "counterfactual_metrics.json",
        "ablation_metrics.json",
        "failure_cases.json",
        "research_report.md",
    }
)


class OverviewStatsResponse(BaseModel):
    """Real benchmark, counterfactual, validation, and experiment overview figures."""

    benchmark_dataset_id: str | None
    twin_dataset_id: str | None
    accepted_benchmark_tasks: int | None
    total_task_candidates: int | None
    rejected_benchmark_tasks: int | None
    benchmark_accounting: CandidateAccounting | None = None
    unique_scenes: int | None
    question_families_count: int
    question_families: list[str]
    topology_families_count: int
    topology_families: list[str]
    accepted_twin_pairs: int | None
    twin_attempted_candidates: int | None = None
    twin_rejected_candidates: int | None = None
    twin_category_distribution: dict[str, int]
    solver_agreement_rate: float | None
    solver_disagreement_count: int | None
    mutation_score: float | None
    mutation_total_experiments: int | None
    mutation_applicable: int | None
    mutation_killed: int | None
    mutation_survived: int | None
    mutation_equivalent: int | None
    mutation_errors: int | None
    control_false_rejection_rate: float | None
    live_experiments_count: int
    successful_live_experiments_count: int
    mock_experiments_count: int
    provider_credentials_configured: dict[str, bool]
    live_evaluation_status: str
    live_blocker_summary: str | None


class TaskBrowserItem(BaseModel):
    """Lightweight paginated task card returned by `GET /api/datasets/{id}/tasks`."""

    task_id: str
    scene_id: str
    question_family: QuestionFamily
    scene_difficulty: int
    topology_family: str
    answer_type: AnswerType
    validation_status: ValidationStatus
    question: str
    image_url: str
    reasoning_depth: int
    solver_agree: bool


class TaskFacets(BaseModel):
    """Available distinct filter facets for a benchmark dataset."""

    question_families: list[str]
    difficulties: list[int]
    topologies: list[str]
    answer_types: list[str]
    validation_statuses: list[str]


class PaginatedTasksResponse(BaseModel):
    """Paginated task listing plus active dataset filter options."""

    dataset_id: str
    total: int
    limit: int
    offset: int
    items: list[TaskBrowserItem]
    facets: TaskFacets


class TaskDetailResponse(BaseModel):
    """Complete verified task payload including dual solver results and complexity proxies."""

    dataset_id: str
    task_id: str
    scene_id: str
    seed: int
    question_family: QuestionFamily
    question_spec: QuestionSpec
    question: str
    image_url: str
    svg_url: str | None = None
    answer_type: AnswerType
    reference_answer: Any
    scene_difficulty: int
    topology_family: str
    theme: str
    complexity: TaskComplexityMetadata
    primary_solver_result: SolverResult
    secondary_solver_result: SolverResult
    validation_status: ValidationStatus
    response_format_instructions: str


class TwinModelComparison(BaseModel):
    """Actual persisted model prediction comparison overlaid onto a twin pair."""

    experiment_id: str
    execution_kind: ExecutionKind
    provider: str
    requested_model: str
    orig_status: str
    twin_status: str
    orig_parsed_answer: Any = None
    twin_parsed_answer: Any = None
    orig_raw_response: str | None = None
    twin_raw_response: str | None = None
    orig_correct: bool
    twin_correct: bool
    pair_complete: bool
    answer_changed: bool | None = None
    classification: str


class TwinPairExplorerItem(BaseModel):
    """Rich counterfactual twin pair payload for the Counterfactual Twin Lab."""

    dataset_id: str
    pair_id: str
    original_task_id: str
    twin_task_id: str
    original_scene_id: str
    twin_scene_id: str
    question_family: QuestionFamily
    scene_difficulty: int
    topology_family: str
    answer_type: AnswerType
    pair_category: PairCategory
    intervention_operator: InterventionOperator
    target_id: str | None = None
    original_value: Any
    modified_value: Any
    intervention_explanation: str
    expected_answer_relationship: str
    verified_answer_relationship: str
    question: str
    original_reference_answer: Any
    twin_reference_answer: Any
    original_image_url: str
    twin_image_url: str
    mask_image_url: str | None = None
    layout_invariance_verified: bool
    semantic_difference_count: int
    changed_pixel_count: int
    changed_pixel_fraction: float
    solvers_agreed_original: bool
    solvers_agreed_twin: bool
    model_comparison: TwinModelComparison | None = None


class TwinFacets(BaseModel):
    """Distinct filter values available across twin pairs."""

    pair_categories: list[str]
    intervention_operators: list[str]
    question_families: list[str]
    difficulties: list[int]


class PaginatedTwinsResponse(BaseModel):
    """Paginated response for `GET /api/twins/search`."""

    dataset_id: str
    total: int
    limit: int
    offset: int
    items: list[TwinPairExplorerItem]
    facets: TwinFacets


class MutationLabResponse(BaseModel):
    """Filtered mutation report payload for Validation Laboratory."""

    report: MutationReport
    selected_category: MutationCategory | None = None


class PlaygroundComponentInfo(BaseModel):
    """Toggleable valve or pump component inside a validated sample scene."""

    component_id: str
    component_type: ComponentType
    current_state: ComponentState
    toggleable_next_state: ComponentState


class PlaygroundQuestionOption(BaseModel):
    """Deterministic question attached to a playground sample scene."""

    task_id: str
    question_family: QuestionFamily
    question: str
    answer_type: AnswerType
    question_spec: QuestionSpec


class PlaygroundSceneItem(BaseModel):
    """Validated scene entry selectable in the deterministic Scene Playground."""

    dataset_id: str
    scene_id: str
    topology_family: str
    difficulty: int
    components: list[PlaygroundComponentInfo]
    questions: list[PlaygroundQuestionOption]


class PlaygroundSimulateRequest(BaseModel):
    """Read-only deterministic intervention request (zero paid API calls)."""

    dataset_id: str
    scene_id: str
    target_component_id: str
    task_id: str


class PlaygroundSimulateResponse(BaseModel):
    """Before/after SVG renders and dual-solver results for a deterministic toggle."""

    scene_id: str
    target_component_id: str
    intervention_description: str
    question: str
    answer_type: AnswerType
    before_svg: str
    after_svg: str
    before_primary: SolverResult
    before_secondary: SolverResult
    after_primary: SolverResult
    after_secondary: SolverResult
    answer_changed: bool
    solvers_agreed_before: bool
    solvers_agreed_after: bool


def scan_datasets(datasets_dir: Path) -> dict[str, tuple[str, Path, dict[str, Any]]]:
    """Discover validated FlowTrace dataset directories inside `datasets_dir`."""
    catalog: dict[str, tuple[str, Path, dict[str, Any]]] = {}
    if not datasets_dir.is_dir():
        return catalog
    for sub in sorted(datasets_dir.iterdir()):
        if not sub.is_dir():
            continue
        manifest_path = sub / "manifest.json"
        if not manifest_path.is_file():
            continue
        try:
            raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        dataset_id = raw.get("dataset_id")
        if not isinstance(dataset_id, str) or not dataset_id:
            continue
        if "pairs_jsonl" in (raw.get("relative_paths") or {}):
            TwinDatasetManifest.model_validate(raw)
            catalog[dataset_id] = ("twins", sub, raw)
        elif "tasks_jsonl" in (raw.get("relative_paths") or {}):
            TaskDatasetManifest.model_validate(raw)
            catalog[dataset_id] = ("benchmark", sub, raw)
        elif "scene_count" in raw:
            DatasetManifest.model_validate(raw)
            catalog[dataset_id] = ("scenes", sub, raw)
    return catalog


def resolve_safe_dataset_file(dataset_root: Path, rel_path: str) -> Path:
    """Resolve an image/SVG artifact safely within approved subdirectories only."""
    if "\\" in rel_path or "\x00" in rel_path:
        raise HTTPException(status_code=400, detail="Invalid artifact path.")
    posix = PurePosixPath(rel_path)
    if posix.is_absolute() or ".." in posix.parts or len(posix.parts) < 2:
        raise HTTPException(status_code=400, detail="Invalid artifact path.")
    if posix.parts[0] not in _ALLOWED_ARTIFACT_DIRS:
        raise HTTPException(status_code=403, detail="Artifact directory is not public.")
    if posix.suffix.lower() not in _ALLOWED_IMAGE_SUFFIXES:
        raise HTTPException(status_code=403, detail="Unsupported artifact file type.")
    root_resolved = dataset_root.resolve()
    target = (root_resolved / Path(*posix.parts)).resolve()
    if root_resolved not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Dataset artifact file not found.")
    return target


def describe_intervention(pair: CounterfactualPairRecord) -> str:
    """Produce a concise, objective engineering description of an intervention."""
    op = pair.intervention_operator
    tid = pair.target_id or "global"
    if op in (
        InterventionOperator.VALVE_STATE,
        InterventionOperator.BYPASS_AVAILABILITY,
        InterventionOperator.PUMP_STATE,
    ):
        return (
            f"{op.value.replace('_', ' ').title()} on {tid}: "
            f"{pair.original_value} -> {pair.modified_value}"
        )
    if op == InterventionOperator.DIRECTION_REVERSAL:
        return (
            f"Direction reversal on connection {tid}: "
            f"{pair.original_value} -> {pair.modified_value}"
        )
    return (
        f"Layout-invariant appearance perturbation ({op.value}): "
        f"{pair.original_value} -> {pair.modified_value}"
    )


def _read_json_if_file(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def build_overview_stats(cfg: FlowTraceConfig, store: ExperimentStore) -> OverviewStatsResponse:
    """Compute real overview statistics directly from disk artifacts and SQLite."""
    catalog = scan_datasets(cfg.paths.datasets_dir)
    bench_entries = [(ds_id, p, raw) for ds_id, (k, p, raw) in catalog.items() if k == "benchmark"]
    twin_entries = [(ds_id, p, raw) for ds_id, (k, p, raw) in catalog.items() if k == "twins"]

    bench_id, bench_path, _ = bench_entries[-1] if bench_entries else (None, None, {})
    twin_id, twin_path, _ = twin_entries[-1] if twin_entries else (None, None, {})

    b_gen = _read_json_if_file(bench_path / "generation_report.json") if bench_path else None
    b_val = _read_json_if_file(bench_path / "validation_report.json") if bench_path else None
    t_gen = _read_json_if_file(twin_path / "generation_report.json") if twin_path else None

    q_fams = sorted((b_gen or {}).get("question_family_distribution", {}).keys())
    topos = sorted((b_gen or {}).get("topology_distribution", {}).keys())

    mut_path = cfg.paths.reports_dir / "mutation_report.json"
    mut_report: MutationReport | None = None
    if mut_path.is_file():
        mut_report = MutationReport.model_validate_json(mut_path.read_text(encoding="utf-8"))

    exps = store.list_experiments(include_mock=True)
    live_exps = [e for e in exps if e.execution_kind == ExecutionKind.LIVE]
    mock_exps = [e for e in exps if e.execution_kind == ExecutionKind.MOCK]
    succ_live = [e for e in live_exps if e.requests_succeeded > 0]

    def _concise_error_summary(err: str | None) -> str:
        if not err:
            return "API failure recorded in SQLite."
        if "403" in err or "PermissionDenied" in err:
            return "API authorization/permission error (HTTP 403)."
        if "404" in err or "NOT_FOUND" in err:
            return "Requested model endpoint not found or deprecated (HTTP 404)."
        if "401" in err or "AuthenticationError" in err:
            return "Authentication error (HTTP 401)."
        if "429" in err or "RateLimit" in err:
            return "Rate limit exceeded (HTTP 429)."
        if "Timeout" in err or "timed out" in err.lower():
            return "Provider request timed out."
        return err.splitlines()[0][:120]

    blocker: str | None = None
    if not succ_live:
        if live_exps:
            latest = live_exps[0]
            outcomes = store.get_outcomes(latest.experiment_id)
            err_sample = next((o.error_reason for o in outcomes if o.error_reason), None)
            blocker = (
                f"Latest live probe ({latest.experiment_id}, {latest.provider.value} / "
                f"{latest.requested_model}) completed 0/{latest.requests_attempted} requests. "
                f"{_concise_error_summary(err_sample)}"
            )
            status_str = "blocked"
        else:
            blocker = "No live evaluation experiment has been executed yet."
            status_str = "pending"
    else:
        blocked_exps = [
            e for e in live_exps if e.requests_succeeded == 0 and e.requests_attempted > 0
        ]
        if blocked_exps:
            parts = [
                f"{e.provider.value} ({e.requested_model}, {e.experiment_id})"
                for e in blocked_exps[:3]
            ]
            blocker = (
                f"Note: {len(blocked_exps)} earlier probe(s) did not complete ("
                + ", ".join(parts)
                + ")."
            )
        status_str = "available"

    benchmark_accounting: CandidateAccounting | None = None
    if b_gen is not None:
        raw_acc = b_gen.get("candidate_accounting")
        if isinstance(raw_acc, dict):
            benchmark_accounting = CandidateAccounting.model_validate(raw_acc)
        else:
            total_c = int(b_gen.get("total_candidates", 0))
            dup_c = int(b_gen.get("semantic_duplicate_count", 0))
            rej_c = int(b_gen.get("rejected_count", 0))
            acc_c = int(b_gen.get("accepted_count", 0))
            dis_c = int(b_gen.get("solver_disagreement_count", 0))
            valid_pool = max(0, total_c - rej_c)
            pre_total = valid_pool + dis_c
            exp_total = int(b_val["total_tasks"]) if b_val and "total_tasks" in b_val else acc_c
            exp_dis = int(b_val.get("solver_disagreement_count", 0)) if b_val else 0
            benchmark_accounting = CandidateAccounting(
                enumerated_candidates=total_c,
                ineligible_candidates=0,
                duplicate_candidates=dup_c,
                attempted_validation=max(0, total_c - dup_c),
                validation_failures=max(0, rej_c - dup_c),
                eligible_unselected_candidates=max(0, valid_pool - acc_c),
                accepted_tasks=acc_c,
                pre_selection_solver_agreed=valid_pool,
                pre_selection_solver_total=pre_total,
                exported_solver_agreed=max(0, exp_total - exp_dis),
                exported_solver_total=exp_total,
            )

    return OverviewStatsResponse(
        benchmark_dataset_id=bench_id,
        twin_dataset_id=twin_id,
        accepted_benchmark_tasks=(
            int(b_val["valid_tasks"])
            if b_val and "valid_tasks" in b_val
            else (int(b_gen["accepted_count"]) if b_gen and "accepted_count" in b_gen else None)
        ),
        total_task_candidates=(
            int(b_gen["total_candidates"]) if b_gen and "total_candidates" in b_gen else None
        ),
        rejected_benchmark_tasks=(
            int(b_gen["rejected_count"]) if b_gen and "rejected_count" in b_gen else None
        ),
        benchmark_accounting=benchmark_accounting,
        unique_scenes=(
            int(b_gen["unique_scenes"]) if b_gen and "unique_scenes" in b_gen else None
        ),
        question_families_count=len(q_fams),
        question_families=q_fams,
        topology_families_count=len(topos),
        topology_families=topos,
        accepted_twin_pairs=(
            int(t_gen["accepted_count"]) if t_gen and "accepted_count" in t_gen else None
        ),
        twin_attempted_candidates=(
            int(t_gen["total_candidates"]) if t_gen and "total_candidates" in t_gen else None
        ),
        twin_rejected_candidates=(
            int(t_gen["rejected_count"]) if t_gen and "rejected_count" in t_gen else None
        ),
        twin_category_distribution=dict((t_gen or {}).get("category_distribution", {})),
        solver_agreement_rate=(
            float(b_gen["solver_agreement_rate_pre_rejection"])
            if b_gen and "solver_agreement_rate_pre_rejection" in b_gen
            else None
        ),
        solver_disagreement_count=(
            int(b_val["solver_disagreement_count"])
            if b_val and "solver_disagreement_count" in b_val
            else None
        ),
        mutation_score=mut_report.mutation_score if mut_report else None,
        mutation_total_experiments=mut_report.total_experiments if mut_report else None,
        mutation_applicable=mut_report.applicable_mutations if mut_report else None,
        mutation_killed=mut_report.killed if mut_report else None,
        mutation_survived=mut_report.survived if mut_report else None,
        mutation_equivalent=mut_report.equivalent if mut_report else None,
        mutation_errors=mut_report.execution_errors if mut_report else None,
        control_false_rejection_rate=(
            mut_report.control_false_rejection_rate if mut_report else None
        ),
        live_experiments_count=len(live_exps),
        successful_live_experiments_count=len(succ_live),
        mock_experiments_count=len(mock_exps),
        provider_credentials_configured=get_provider_credential_status(),
        live_evaluation_status=status_str,
        live_blocker_summary=blocker,
    )


def load_benchmark_tasks(ds_path: Path) -> list[BenchmarkTaskRecord]:
    """Load validated BenchmarkTaskRecord items from a benchmark or twin dataset."""
    tasks_path = ds_path / "tasks.jsonl"
    if not tasks_path.is_file():
        raise HTTPException(status_code=404, detail="tasks.jsonl not found in dataset.")
    return [
        BenchmarkTaskRecord.model_validate_json(line)
        for line in tasks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def build_twin_explorer_items(
    *,
    ds_id: str,
    ds_path: Path,
    store: ExperimentStore,
    experiment_id: str | None = None,
) -> list[TwinPairExplorerItem]:
    """Load twin pairs and optionally overlay persisted model predictions from SQLite."""
    pairs_path = ds_path / "pairs.jsonl"
    if not pairs_path.is_file():
        raise HTTPException(status_code=404, detail="pairs.jsonl not found in twin dataset.")
    pairs = [
        CounterfactualPairRecord.model_validate_json(line)
        for line in pairs_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    exp_rec = store.get_experiment(experiment_id) if experiment_id else None
    outcomes_by_task: dict[str, Any] = {}
    pair_rows_by_id: dict[str, dict[str, Any]] = {}
    if exp_rec is not None:
        outcomes = [
            o for o in store.get_outcomes(exp_rec.experiment_id)
            if o.evaluation_mode == EvaluationMode.IMAGE
        ]
        outcomes_by_task = {o.task_id: o for o in outcomes}
        pair_rows_by_id = {
            r["pair_id"]: r for r in derive_pair_outcome_rows(pairs, outcomes_by_task)
        }

    items: list[TwinPairExplorerItem] = []
    for p in pairs:
        orig_url = f"/api/datasets/{ds_id}/files/{p.original_image_path}"
        twin_url = f"/api/datasets/{ds_id}/files/{p.twin_image_path}"
        mask_url = (
            f"/api/datasets/{ds_id}/files/audit/masks/{p.visual_diff.mask_path}"
            if p.visual_diff.mask_path
            else None
        )
        comp: TwinModelComparison | None = None
        if exp_rec is not None and (
            p.original_task_id in outcomes_by_task or p.twin_task_id in outcomes_by_task
        ):
            o_orig = outcomes_by_task.get(p.original_task_id)
            o_twin = outcomes_by_task.get(p.twin_task_id)
            row = pair_rows_by_id.get(p.pair_id, {})
            pair_complete = bool(row.get("pair_complete"))
            orig_ok = bool(row.get("orig_correct"))
            twin_ok = bool(row.get("twin_correct"))
            changed = row.get("answer_changed")

            if not pair_complete:
                cls = "incomplete"
            elif p.pair_category == PairCategory.ANSWER_CHANGING_SEMANTIC:
                if twin_ok and changed:
                    cls = "correctly_changed"
                elif orig_ok and changed is False:
                    cls = "incorrect_persistence"
                else:
                    cls = "incorrect_change"
            else:
                if twin_ok and changed is False:
                    cls = "correct_preservation"
                elif changed:
                    cls = "incorrect_change"
                else:
                    cls = "incorrect_persistence"

            comp = TwinModelComparison(
                experiment_id=exp_rec.experiment_id,
                execution_kind=exp_rec.execution_kind,
                provider=exp_rec.provider.value,
                requested_model=exp_rec.requested_model,
                orig_status=row.get("orig_status", "skipped"),
                twin_status=row.get("twin_status", "skipped"),
                orig_parsed_answer=o_orig.parsed_answer if o_orig else None,
                twin_parsed_answer=o_twin.parsed_answer if o_twin else None,
                orig_raw_response=o_orig.raw_response if o_orig else None,
                twin_raw_response=o_twin.raw_response if o_twin else None,
                orig_correct=orig_ok,
                twin_correct=twin_ok,
                pair_complete=pair_complete,
                answer_changed=changed,
                classification=cls,
            )

        items.append(
            TwinPairExplorerItem(
                dataset_id=ds_id,
                pair_id=p.pair_id,
                original_task_id=p.original_task_id,
                twin_task_id=p.twin_task_id,
                original_scene_id=p.original_scene_id,
                twin_scene_id=p.twin_scene_id,
                question_family=p.question_family,
                scene_difficulty=p.scene_difficulty,
                topology_family=p.topology_family,
                answer_type=p.answer_type,
                pair_category=p.pair_category,
                intervention_operator=p.intervention_operator,
                target_id=p.target_id,
                original_value=p.original_value,
                modified_value=p.modified_value,
                intervention_explanation=describe_intervention(p),
                expected_answer_relationship=p.expected_answer_relationship.value,
                verified_answer_relationship=p.verified_answer_relationship.value,
                question=p.question,
                original_reference_answer=p.original_reference_answer,
                twin_reference_answer=p.twin_reference_answer,
                original_image_url=orig_url,
                twin_image_url=twin_url,
                mask_image_url=mask_url,
                layout_invariance_verified=p.layout_invariance_verified,
                semantic_difference_count=p.semantic_difference_count,
                changed_pixel_count=p.visual_diff.changed_pixel_count,
                changed_pixel_fraction=p.visual_diff.changed_pixel_fraction,
                solvers_agreed_original=compare_answers(
                    p.answer_type,
                    p.primary_solver_original.answer,
                    p.secondary_solver_original.answer,
                ),
                solvers_agreed_twin=compare_answers(
                    p.answer_type,
                    p.primary_solver_twin.answer,
                    p.secondary_solver_twin.answer,
                ),
                model_comparison=comp,
            )
        )
    return items


def list_playground_scenes(
    catalog: dict[str, tuple[str, Path, dict[str, Any]]],
    *,
    max_scenes: int = 8,
) -> list[PlaygroundSceneItem]:
    """Select representative validated scenes with toggleable valves/pumps & questions."""
    bench = [(ds_id, p, raw) for ds_id, (k, p, raw) in catalog.items() if k == "benchmark"]
    if not bench:
        return []
    ds_id, ds_path, raw = bench[-1]
    scene_map: dict[str, dict[str, str]] = raw.get("scene_map", {})
    tasks = load_benchmark_tasks(ds_path)

    tasks_by_scene: dict[str, list[BenchmarkTaskRecord]] = {}
    for t in tasks:
        if t.question_family in (
            QuestionFamily.OPERATIONAL_REACHABILITY,
            QuestionFamily.MULTI_HOP_PATH,
            QuestionFamily.CRITICAL_COMPONENT,
            QuestionFamily.ALTERNATIVE_ROUTING,
        ):
            tasks_by_scene.setdefault(t.scene_id, []).append(t)

    selected: list[PlaygroundSceneItem] = []
    for scene_id, paths in sorted(scene_map.items()):
        scene_tasks = tasks_by_scene.get(scene_id, [])
        scene_rel = paths.get("scene_json")
        if not scene_tasks or not scene_rel:
            continue
        scene_file = ds_path / scene_rel
        if not scene_file.is_file():
            continue
        scene = SceneGraph.model_validate_json(scene_file.read_text(encoding="utf-8"))
        toggles: list[PlaygroundComponentInfo] = []
        for comp in scene.components:
            if comp.component_type == ComponentType.VALVE and comp.state in (
                ComponentState.OPEN,
                ComponentState.CLOSED,
            ):
                nxt = (
                    ComponentState.CLOSED
                    if comp.state == ComponentState.OPEN
                    else ComponentState.OPEN
                )
                toggles.append(
                    PlaygroundComponentInfo(
                        component_id=comp.component_id,
                        component_type=comp.component_type,
                        current_state=comp.state,
                        toggleable_next_state=nxt,
                    )
                )
            elif comp.component_type == ComponentType.PUMP and comp.state in (
                ComponentState.ON,
                ComponentState.OFF,
            ):
                nxt = (
                    ComponentState.OFF if comp.state == ComponentState.ON else ComponentState.ON
                )
                toggles.append(
                    PlaygroundComponentInfo(
                        component_id=comp.component_id,
                        component_type=comp.component_type,
                        current_state=comp.state,
                        toggleable_next_state=nxt,
                    )
                )
        if not toggles:
            continue
        selected.append(
            PlaygroundSceneItem(
                dataset_id=ds_id,
                scene_id=scene_id,
                topology_family=str(scene.metadata.get("topology_family", "unknown")),
                difficulty=int(
                    scene.metadata.get("difficulty", scene_tasks[0].scene_difficulty)
                ),
                components=toggles[:8],
                questions=[
                    PlaygroundQuestionOption(
                        task_id=t.task_id,
                        question_family=t.question_family,
                        question=t.question,
                        answer_type=t.answer_type,
                        question_spec=t.question_spec,
                    )
                    for t in scene_tasks[:4]
                ],
            )
        )
        if len(selected) >= max_scenes:
            break
    return selected


def run_playground_simulation(
    catalog: dict[str, tuple[str, Path, dict[str, Any]]],
    req: PlaygroundSimulateRequest,
) -> PlaygroundSimulateResponse:
    """Apply a bounded deterministic valve/pump toggle, re-render SVG, and dual-solve."""
    entry = catalog.get(req.dataset_id)
    if entry is None or entry[0] != "benchmark":
        raise HTTPException(
            status_code=404, detail=f"Benchmark dataset {req.dataset_id!r} missing."
        )
    _, ds_path, raw = entry
    scene_entry = raw.get("scene_map", {}).get(req.scene_id)
    if not scene_entry or "scene_json" not in scene_entry:
        raise HTTPException(status_code=404, detail=f"Scene {req.scene_id!r} not found.")
    scene_file = ds_path / scene_entry["scene_json"]
    if not scene_file.is_file():
        raise HTTPException(status_code=404, detail="Scene JSON file not found.")

    scene = SceneGraph.model_validate_json(scene_file.read_text(encoding="utf-8"))
    target_comp = next(
        (c for c in scene.components if c.component_id == req.target_component_id),
        None,
    )
    if target_comp is None:
        raise HTTPException(
            status_code=404,
            detail=f"Component {req.target_component_id!r} not in scene {req.scene_id!r}.",
        )

    tasks = load_benchmark_tasks(ds_path)
    task = next(
        (t for t in tasks if t.task_id == req.task_id and t.scene_id == req.scene_id),
        None,
    )
    if task is None:
        raise HTTPException(status_code=404, detail=f"Task {req.task_id!r} not found for scene.")

    try:
        if target_comp.component_type == ComponentType.VALVE:
            res = apply_valve_state_intervention(scene, target_comp.component_id)
        elif target_comp.component_type == ComponentType.PUMP:
            res = apply_pump_state_intervention(scene, target_comp.component_id)
        else:
            raise HTTPException(
                status_code=422,
                detail="Only valves and pumps can be toggled in the deterministic playground.",
            )
    except InterventionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    before_svg = render_scene_svg(scene)
    after_svg = render_scene_svg(res.twin_scene)
    primary = NetworkXSolver()
    secondary = NativePythonSolver()

    b_p = primary.solve(scene, task.question_spec)
    b_s = secondary.solve(scene, task.question_spec)
    a_p = primary.solve(res.twin_scene, task.question_spec)
    a_s = secondary.solve(res.twin_scene, task.question_spec)

    agreed_before = b_p.success and b_s.success and compare_answers(
        task.answer_type, b_p.answer, b_s.answer
    )
    agreed_after = a_p.success and a_s.success and compare_answers(
        task.answer_type, a_p.answer, a_s.answer
    )
    ans_changed = not compare_answers(task.answer_type, b_p.answer, a_p.answer)

    return PlaygroundSimulateResponse(
        scene_id=req.scene_id,
        target_component_id=req.target_component_id,
        intervention_description=(
            f"{target_comp.component_type.value} {target_comp.component_id}: "
            f"{res.original_value} -> {res.modified_value}"
        ),
        question=task.question,
        answer_type=task.answer_type,
        before_svg=before_svg,
        after_svg=after_svg,
        before_primary=b_p,
        before_secondary=b_s,
        after_primary=a_p,
        after_secondary=a_s,
        answer_changed=ans_changed,
        solvers_agreed_before=agreed_before,
        solvers_agreed_after=agreed_after,
    )


def validate_allowed_report_filename(filename: str) -> str:
    """Validate downloadable experiment report filenames against strict allowlist."""
    if filename not in _ALLOWED_REPORT_FILES:
        raise HTTPException(status_code=404, detail=f"Unknown report artifact: {filename!r}")
    return filename
