"""Counterfactual twin generation pipeline with dual-solver and visual verification."""

from __future__ import annotations

import hashlib
import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from flowtrace.counterfactual.audit import write_twin_audit_gallery
from flowtrace.counterfactual.diff import verify_semantic_and_layout_invariance
from flowtrace.counterfactual.operators import (
    InterventionError,
    apply_appearance_intervention,
    apply_bypass_availability_intervention,
    apply_direction_reversal_intervention,
    apply_pump_state_intervention,
    apply_valve_state_intervention,
    find_bypass_valve_ids,
    find_reversible_connection_ids,
)
from flowtrace.counterfactual.visual_diff import compute_visual_diff
from flowtrace.reasoning.primary_solver import NetworkXSolver
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.renderer.raster import RenderingError, rasterize_svg_to_png
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.schemas.counterfactual import (
    AnswerRelationship,
    CounterfactualPairRecord,
    InterventionOperator,
    PairCategory,
    RejectedPairRecord,
    TwinDatasetManifest,
    TwinGenerationReport,
    TwinValidationReport,
)
from flowtrace.schemas.generation import VisualTheme
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    QuestionFamily,
    TaskDatasetManifest,
)
from flowtrace.schemas.scene import ComponentState, ComponentType, SceneGraph
from flowtrace.schemas.task import ValidationStatus, compare_answers
from flowtrace.seed import SeedContext, derive_seed
from flowtrace.tasks.complexity import compute_task_complexity
from flowtrace.tasks.templates import compute_opaque_task_id, compute_semantic_fingerprint
from flowtrace.validation.scene_validator import validate_scene_bundle
from flowtrace.validation.task_validator import validate_task_bundle
from flowtrace.validation.twin_validator import validate_twin_dataset


class TwinGenerationError(RuntimeError):
    """Raised when counterfactual twin generation fails or would overwrite existing data."""


@dataclass(frozen=True, slots=True)
class _CandidateIntervention:
    pair_category: PairCategory
    operator: InterventionOperator
    target_id: str | None
    original_value: Any
    modified_value: Any
    twin_scene: SceneGraph
    twin_theme: VisualTheme
    twin_svg: str
    twin_png: bytes
    appearance_params: dict[str, Any]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _opaque_image_filename(png_bytes: bytes) -> str:
    return f"img_{_sha256_bytes(png_bytes)[:12]}.png"


def _compute_pair_id(
    orig_task_id: str,
    operator: InterventionOperator,
    target_id: str | None,
    modified_value: Any,
) -> str:
    payload = json.dumps(
        {
            "orig_task_id": orig_task_id,
            "operator": operator.value,
            "target_id": target_id,
            "modified_value": str(modified_value),
        },
        sort_keys=True,
    ).encode("utf-8")
    return f"ftp_{hashlib.sha256(payload).hexdigest()[:14]}"


def _find_semantic_candidates_for_task(
    task: BenchmarkTaskRecord,
    scene: SceneGraph,
    *,
    max_per_task: int = 8,
) -> list[tuple[InterventionOperator, str]]:
    """Use QuestionSpec to select bounded candidate interventions for a task."""
    spec = task.question_spec
    cmap = scene.component_map()
    candidates: list[tuple[InterventionOperator, str]] = []
    seen: set[tuple[InterventionOperator, str]] = set()

    def _add(op: InterventionOperator, tid: str) -> None:
        if (op, tid) not in seen:
            seen.add((op, tid))
            candidates.append((op, tid))

    bypass_valves = set(find_bypass_valve_ids(scene))
    toggleable_valves = sorted(
        c.component_id
        for c in scene.components
        if c.component_type == ComponentType.VALVE
        and c.state in (ComponentState.OPEN, ComponentState.CLOSED)
    )
    toggleable_pumps = sorted(
        c.component_id
        for c in scene.components
        if c.component_type == ComponentType.PUMP
        and c.state in (ComponentState.ON, ComponentState.OFF)
    )

    if spec.question_family == QuestionFamily.STATE_RECOGNITION:
        tid = spec.target_id or (
            spec.relevant_component_ids[0] if spec.relevant_component_ids else ""
        )
        if tid in cmap:
            if cmap[tid].component_type == ComponentType.VALVE and tid in toggleable_valves:
                _add(InterventionOperator.VALVE_STATE, tid)
            elif cmap[tid].component_type == ComponentType.PUMP and tid in toggleable_pumps:
                _add(InterventionOperator.PUMP_STATE, tid)

    # Prioritize bypass valves, then other valves & pumps, then clean reversible edges
    for vid in sorted(bypass_valves):
        _add(InterventionOperator.BYPASS_AVAILABILITY, vid)
    for vid in toggleable_valves:
        if vid not in bypass_valves:
            _add(InterventionOperator.VALVE_STATE, vid)
    for pid in toggleable_pumps:
        _add(InterventionOperator.PUMP_STATE, pid)
    for eid in find_reversible_connection_ids(scene)[:2]:
        _add(InterventionOperator.DIRECTION_REVERSAL, eid)

    return candidates[:max_per_task]


def generate_twin_dataset(
    *,
    tasks_dataset_dir: Path,
    output_dir: Path,
    count: int = 100,
    master_seed: int = 42,
    overwrite: bool = False,
    salt: str = "flowtrace-v1",
) -> tuple[TwinDatasetManifest, TwinGenerationReport, TwinValidationReport]:
    """Generate, validate, and export a Phase 04 counterfactual twin dataset."""
    if count <= 0:
        raise TwinGenerationError(f"count must be positive, got {count}.")

    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise TwinGenerationError(
                f"Output directory {output_dir} already exists and is non-empty. "
                "Pass --overwrite to replace it."
            )
        shutil.rmtree(output_dir)

    manifest_path = tasks_dataset_dir / "manifest.json"
    tasks_path = tasks_dataset_dir / "tasks.jsonl"
    if not manifest_path.is_file() or not tasks_path.is_file():
        raise TwinGenerationError(f"Source tasks dataset incomplete under {tasks_dataset_dir}.")

    gen_start = time.perf_counter()
    src_manifest = TaskDatasetManifest.model_validate_json(
        manifest_path.read_text(encoding="utf-8")
    )
    src_tasks = [
        BenchmarkTaskRecord.model_validate_json(ln)
        for ln in tasks_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]

    # Cache source scenes, SVGs, and PNGs
    scene_cache: dict[str, tuple[SceneGraph, str, bytes]] = {}
    for sid, paths in src_manifest.scene_map.items():
        s = SceneGraph.from_json(
            (tasks_dataset_dir / paths["scene_json"]).read_text(encoding="utf-8")
        )
        svg = (tasks_dataset_dir / paths["diagram_svg"]).read_text(encoding="utf-8")
        png = (tasks_dataset_dir / paths["image_png"]).read_bytes()
        scene_cache[sid] = (s, svg, png)

    # Category quotas (50% answer-changing semantic, 20% answer-preserving semantic, 30% appearance)
    q_a = max(1, round(count * 0.50))
    q_b = max(1, round(count * 0.20))
    q_c = max(0, count - q_a - q_b)
    quotas = {
        PairCategory.ANSWER_CHANGING_SEMANTIC: q_a,
        PairCategory.ANSWER_PRESERVING_SEMANTIC: q_b,
        PairCategory.APPEARANCE_ONLY: q_c,
    }

    rng = SeedContext(base_seed=master_seed, salt=salt).python_rng("twin_generation")
    shuffled_tasks = list(src_tasks)
    rng.shuffle(shuffled_tasks)

    primary = NetworkXSolver()
    secondary = NativePythonSolver()

    pools: dict[
        PairCategory,
        list[
            tuple[
                CounterfactualPairRecord,
                BenchmarkTaskRecord,
                BenchmarkTaskRecord,
                SceneGraph,
                str,
                bytes,
                SceneGraph,
                str,
                bytes,
            ]
        ],
    ] = {c: [] for c in PairCategory}
    rejected: list[RejectedPairRecord] = []
    rejection_reasons: dict[str, int] = {}
    solver_disagreements = 0
    total_candidates = 0
    seen_pair_keys: set[tuple[str, str, str | None]] = set()
    validated_twin_scenes: set[str] = set()

    def _reject(
        pair_id: str,
        orig_task_id: str,
        cat: PairCategory,
        op: InterventionOperator,
        tid: str | None,
        reasons: list[str],
    ) -> None:
        for r in reasons:
            k = r.split(":")[0]
            rejection_reasons[k] = rejection_reasons.get(k, 0) + 1
        rejected.append(
            RejectedPairRecord(
                pair_id=pair_id,
                original_task_id=orig_task_id,
                pair_category=cat,
                intervention_operator=op,
                target_id=tid,
                rejection_reasons=reasons,
            )
        )

    # Phase 1: Search semantic candidates (Category A & Category B)
    # Build enough buffer in both buckets before stopping
    cap_a = q_a + 20
    cap_b = q_b + 20
    for task in shuffled_tasks:
        if (
            len(pools[PairCategory.ANSWER_CHANGING_SEMANTIC]) >= cap_a
            and len(pools[PairCategory.ANSWER_PRESERVING_SEMANTIC]) >= cap_b
        ):
            break

        orig_scene, orig_svg, orig_png = scene_cache[task.scene_id]
        orig_theme = VisualTheme(task.theme)
        cand_ops = _find_semantic_candidates_for_task(task, orig_scene, max_per_task=10)

        for op, tid in cand_ops:
            key = (task.task_id, op.value, tid)
            if key in seen_pair_keys:
                continue
            seen_pair_keys.add(key)

            try:
                if op == InterventionOperator.VALVE_STATE:
                    res = apply_valve_state_intervention(orig_scene, tid)
                elif op == InterventionOperator.PUMP_STATE:
                    res = apply_pump_state_intervention(orig_scene, tid)
                elif op == InterventionOperator.BYPASS_AVAILABILITY:
                    res = apply_bypass_availability_intervention(orig_scene, tid)
                else:
                    res = apply_direction_reversal_intervention(orig_scene, tid)
            except InterventionError:
                continue

            total_candidates += 1
            twin_scene = res.twin_scene

            # Solve both original and twin independently
            p_orig = primary.solve(orig_scene, task.question_spec)
            s_orig = secondary.solve(orig_scene, task.question_spec)
            p_twin = primary.solve(twin_scene, task.question_spec)
            s_twin = secondary.solve(twin_scene, task.question_spec)

            pair_id = _compute_pair_id(task.task_id, op, tid, res.modified_value)

            if not (p_orig.success and s_orig.success and p_twin.success and s_twin.success):
                _reject(
                    pair_id,
                    task.task_id,
                    PairCategory.ANSWER_CHANGING_SEMANTIC,
                    op,
                    tid,
                    ["solver_failure_or_ineligible_twin"],
                )
                continue

            if not compare_answers(task.answer_type, p_twin.answer, s_twin.answer):
                solver_disagreements += 1
                _reject(
                    pair_id,
                    task.task_id,
                    PairCategory.ANSWER_CHANGING_SEMANTIC,
                    op,
                    tid,
                    ["solver_disagreement"],
                )
                continue

            answers_same = compare_answers(task.answer_type, p_orig.answer, p_twin.answer)
            cat = (
                PairCategory.ANSWER_PRESERVING_SEMANTIC
                if answers_same
                else PairCategory.ANSWER_CHANGING_SEMANTIC
            )
            rel = AnswerRelationship.PRESERVED if answers_same else AnswerRelationship.CHANGED

            # Skip if this category buffer is already full
            if cat == PairCategory.ANSWER_CHANGING_SEMANTIC and len(pools[cat]) >= cap_a:
                continue
            if cat == PairCategory.ANSWER_PRESERVING_SEMANTIC and len(pools[cat]) >= cap_b:
                continue

            # Render twin SVG & PNG
            try:
                twin_svg = render_scene_svg(twin_scene, theme=orig_theme)
                twin_png, _, _ = rasterize_svg_to_png(twin_svg)
            except RenderingError as exc:
                _reject(pair_id, task.task_id, cat, op, tid, [f"rendering_error: {exc}"])
                continue

            # Validate twin scene & semantic/layout/visual diffs
            sem_diff = verify_semantic_and_layout_invariance(
                orig_scene,
                twin_scene,
                pair_category=cat,
                operator=op,
                target_id=tid,
            )
            if sem_diff.errors:
                _reject(pair_id, task.task_id, cat, op, tid, sem_diff.errors)
                continue

            if twin_scene.scene_id not in validated_twin_scenes:
                sval = validate_scene_bundle(twin_scene, twin_svg, twin_png)
                if not sval.passed:
                    _reject(pair_id, task.task_id, cat, op, tid, sval.errors)
                    continue
                validated_twin_scenes.add(twin_scene.scene_id)

            vdiff, v_errs = compute_visual_diff(
                orig_scene,
                orig_png,
                twin_png,
                pair_category=cat,
                operator=op,
                target_id=tid,
            )
            if v_errs:
                _reject(pair_id, task.task_id, cat, op, tid, v_errs)
                continue

            twin_fp = compute_semantic_fingerprint(twin_scene.scene_id, task.question_spec)
            twin_task_id = compute_opaque_task_id(twin_fp)
            orig_img_rel = f"images/{_opaque_image_filename(orig_png)}"
            twin_img_rel = f"images/{_opaque_image_filename(twin_png)}"

            twin_task = BenchmarkTaskRecord(
                task_id=twin_task_id,
                scene_id=twin_scene.scene_id,
                seed=twin_scene.seed,
                question_family=task.question_family,
                question_spec=task.question_spec,
                question=task.question,
                image_path=twin_img_rel,
                answer_type=task.answer_type,
                reference_answer=p_twin.answer,  # type: ignore[arg-type]
                scene_difficulty=task.scene_difficulty,
                topology_family=task.topology_family,
                theme=task.theme,
                complexity=compute_task_complexity(twin_scene, task.question_spec, p_twin.answer),  # type: ignore[arg-type]
                semantic_fingerprint=twin_fp,
                primary_solver_result=p_twin,
                secondary_solver_result=s_twin,
                validation_status=ValidationStatus.VALID,
                response_format_instructions=task.response_format_instructions,
                generation_metadata={"derived_from_task": task.task_id, "pair_id": pair_id},
            )
            orig_task_export = task.model_copy(update={"image_path": orig_img_rel})

            # Validate twin task bundle (e.g. no CRITICAL_COMPONENT ambiguity on unreachable)
            t_errs = validate_task_bundle(
                twin_task,
                twin_scene,
                svg_text=twin_svg,
                png_bytes=twin_png,
                png_verified=True,
                recompute_solvers=False,
            )
            if t_errs:
                _reject(pair_id, task.task_id, cat, op, tid, t_errs)
                continue

            pair_rec = CounterfactualPairRecord(
                pair_id=pair_id,
                original_task_id=orig_task_export.task_id,
                twin_task_id=twin_task.task_id,
                original_scene_id=orig_scene.scene_id,
                twin_scene_id=twin_scene.scene_id,
                question_family=task.question_family,
                question_spec=task.question_spec,
                question=task.question,
                answer_type=task.answer_type,
                scene_difficulty=task.scene_difficulty,
                topology_family=task.topology_family,
                pair_category=cat,
                intervention_operator=op,
                target_id=tid,
                original_value=res.original_value,
                modified_value=res.modified_value,
                appearance_params={},
                expected_answer_relationship=rel,
                verified_answer_relationship=rel,
                original_reference_answer=task.reference_answer,
                twin_reference_answer=p_twin.answer,  # type: ignore[arg-type]
                original_image_path=orig_img_rel,
                twin_image_path=twin_img_rel,
                layout_invariance_verified=sem_diff.layout_invariance_verified,
                semantic_difference_count=sem_diff.semantic_difference_count,
                visual_diff=vdiff,
                primary_solver_original=p_orig,
                secondary_solver_original=s_orig,
                primary_solver_twin=p_twin,
                secondary_solver_twin=s_twin,
                generation_seed=derive_seed(master_seed, "pair", pair_id, salt=salt),
                validation_status=ValidationStatus.VALID,
            )
            pools[cat].append(
                (
                    pair_rec,
                    orig_task_export,
                    twin_task,
                    orig_scene,
                    orig_svg,
                    orig_png,
                    twin_scene,
                    twin_svg,
                    twin_png,
                )
            )

    # Phase 2: Generate Category C appearance-only twins
    appearance_ops = [
        InterventionOperator.THEME_MONOCHROME,
        InterventionOperator.THEME_BLUEPRINT,
        InterventionOperator.STROKE_WEIGHT,
        InterventionOperator.FONT_SCALE,
    ]
    app_idx = 0
    for task in shuffled_tasks:
        if len(pools[PairCategory.APPEARANCE_ONLY]) >= q_c + 10:
            break
        orig_scene, orig_svg, orig_png = scene_cache[task.scene_id]
        orig_theme = VisualTheme(task.theme)
        op = appearance_ops[app_idx % len(appearance_ops)]
        app_idx += 1

        try:
            app_res = apply_appearance_intervention(orig_scene, op, original_theme=orig_theme)
        except InterventionError:
            continue

        total_candidates += 1
        pair_id = _compute_pair_id(task.task_id, op, None, app_res.modified_value)

        try:
            twin_svg = render_scene_svg(
                app_res.twin_scene,
                theme=app_res.theme,
                style=app_res.style_options,
            )
            twin_png, _, _ = rasterize_svg_to_png(twin_svg)
        except RenderingError as exc:
            _reject(pair_id, task.task_id, PairCategory.APPEARANCE_ONLY, op, None, [str(exc)])
            continue

        sem_diff = verify_semantic_and_layout_invariance(
            orig_scene,
            app_res.twin_scene,
            pair_category=PairCategory.APPEARANCE_ONLY,
            operator=op,
            target_id=None,
        )
        if sem_diff.errors:
            _reject(pair_id, task.task_id, PairCategory.APPEARANCE_ONLY, op, None, sem_diff.errors)
            continue

        sval = validate_scene_bundle(app_res.twin_scene, twin_svg, twin_png)
        if not sval.passed:
            _reject(pair_id, task.task_id, PairCategory.APPEARANCE_ONLY, op, None, sval.errors)
            continue

        vdiff, v_errs = compute_visual_diff(
            orig_scene,
            orig_png,
            twin_png,
            pair_category=PairCategory.APPEARANCE_ONLY,
            operator=op,
            target_id=None,
        )
        if v_errs or vdiff.changed_pixel_count <= 0:
            _reject(
                pair_id,
                task.task_id,
                PairCategory.APPEARANCE_ONLY,
                op,
                None,
                v_errs or ["appearance_no_visual_diff"],
            )
            continue

        p_orig = primary.solve(orig_scene, task.question_spec)
        s_orig = secondary.solve(orig_scene, task.question_spec)
        p_twin = primary.solve(app_res.twin_scene, task.question_spec)
        s_twin = secondary.solve(app_res.twin_scene, task.question_spec)
        if not (
            p_orig.success
            and s_orig.success
            and p_twin.success
            and s_twin.success
            and compare_answers(task.answer_type, p_orig.answer, p_twin.answer)
            and compare_answers(task.answer_type, p_twin.answer, s_twin.answer)
        ):
            _reject(
                pair_id,
                task.task_id,
                PairCategory.APPEARANCE_ONLY,
                op,
                None,
                ["appearance_solver_mismatch"],
            )
            continue

        orig_img_rel = f"images/{_opaque_image_filename(orig_png)}"
        twin_img_rel = f"images/{_opaque_image_filename(twin_png)}"
        twin_task_id = compute_opaque_task_id(
            hashlib.sha256(
                f"{task.semantic_fingerprint}:{op.value}:{app_res.modified_value}".encode()
            ).hexdigest()
        )
        twin_task = task.model_copy(
            update={
                "task_id": twin_task_id,
                "image_path": twin_img_rel,
                "theme": app_res.theme.value,
                "generation_metadata": {"derived_from_task": task.task_id, "pair_id": pair_id},
            }
        )
        orig_task_export = task.model_copy(update={"image_path": orig_img_rel})

        pair_rec = CounterfactualPairRecord(
            pair_id=pair_id,
            original_task_id=orig_task_export.task_id,
            twin_task_id=twin_task.task_id,
            original_scene_id=orig_scene.scene_id,
            twin_scene_id=app_res.twin_scene.scene_id,
            question_family=task.question_family,
            question_spec=task.question_spec,
            question=task.question,
            answer_type=task.answer_type,
            scene_difficulty=task.scene_difficulty,
            topology_family=task.topology_family,
            pair_category=PairCategory.APPEARANCE_ONLY,
            intervention_operator=op,
            target_id=None,
            original_value=app_res.original_value,
            modified_value=app_res.modified_value,
            appearance_params=app_res.appearance_params,
            expected_answer_relationship=AnswerRelationship.PRESERVED,
            verified_answer_relationship=AnswerRelationship.PRESERVED,
            original_reference_answer=task.reference_answer,
            twin_reference_answer=p_twin.answer,  # type: ignore[arg-type]
            original_image_path=orig_img_rel,
            twin_image_path=twin_img_rel,
            layout_invariance_verified=sem_diff.layout_invariance_verified,
            semantic_difference_count=sem_diff.semantic_difference_count,
            visual_diff=vdiff,
            primary_solver_original=p_orig,
            secondary_solver_original=s_orig,
            primary_solver_twin=p_twin,
            secondary_solver_twin=s_twin,
            generation_seed=derive_seed(master_seed, "pair", pair_id, salt=salt),
            validation_status=ValidationStatus.VALID,
        )
        pools[PairCategory.APPEARANCE_ONLY].append(
            (
                pair_rec,
                orig_task_export,
                twin_task,
                orig_scene,
                orig_svg,
                orig_png,
                app_res.twin_scene,
                twin_svg,
                twin_png,
            )
        )

    # Select balanced final pairs respecting category targets and operator diversity
    selected_items = []
    for cat in (
        PairCategory.ANSWER_CHANGING_SEMANTIC,
        PairCategory.ANSWER_PRESERVING_SEMANTIC,
        PairCategory.APPEARANCE_ONLY,
    ):
        cat_pool = pools[cat]
        # Round-robin across operators inside each category so all operators appear
        by_op: dict[str, list[Any]] = {}
        for item in cat_pool:
            by_op.setdefault(item[0].intervention_operator.value, []).append(item)
        op_keys = sorted(by_op.keys())
        op_cur = {k: 0 for k in op_keys}
        taken = 0
        target_q = quotas[cat]
        while taken < target_q:
            progressed = False
            for k in op_keys:
                if taken >= target_q:
                    break
                if op_cur[k] < len(by_op[k]):
                    selected_items.append(by_op[k][op_cur[k]])
                    op_cur[k] += 1
                    taken += 1
                    progressed = True
            if not progressed:
                break

    if len(selected_items) < count:
        # Top up from any remaining valid pool items if needed
        chosen_pids = {it[0].pair_id for it in selected_items}
        for cat in PairCategory:
            for it in pools[cat]:
                if len(selected_items) >= count:
                    break
                if it[0].pair_id not in chosen_pids:
                    selected_items.append(it)
                    chosen_pids.add(it[0].pair_id)

    if len(selected_items) < count:
        raise TwinGenerationError(
            f"Requested {count} valid twin pairs, but only {len(selected_items)} "
            f"could be constructed."
        )

    gen_duration = round(time.perf_counter() - gen_start, 3)

    # Export dataset artifacts without unnecessary duplication
    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir = output_dir / "images"
    scenes_dir = output_dir / "scenes"
    masks_dir = output_dir / "audit" / "masks"
    images_dir.mkdir(parents=True, exist_ok=True)
    scenes_dir.mkdir(parents=True, exist_ok=True)
    masks_dir.mkdir(parents=True, exist_ok=True)

    scene_map: dict[str, dict[str, str]] = {}
    unique_tasks: dict[str, BenchmarkTaskRecord] = {}
    final_pairs: list[CounterfactualPairRecord] = []

    for (
        pair_rec,
        orig_task,
        twin_task,
        orig_scene,
        orig_svg,
        orig_png,
        twin_scene,
        twin_svg,
        twin_png,
    ) in selected_items:
        # Save visual diff mask for semantic interventions
        mask_rel: str | None = None
        if pair_rec.pair_category != PairCategory.APPEARANCE_ONLY:
            mask_path = masks_dir / f"mask_{pair_rec.pair_id}.png"
            vdiff_with_mask, _ = compute_visual_diff(
                orig_scene,
                orig_png,
                twin_png,
                pair_category=pair_rec.pair_category,
                operator=pair_rec.intervention_operator,
                target_id=pair_rec.target_id,
                mask_output_path=mask_path,
            )
            mask_rel = vdiff_with_mask.mask_path
            pair_rec = pair_rec.model_copy(
                update={
                    "visual_diff": pair_rec.visual_diff.model_copy(update={"mask_path": mask_rel})
                }
            )

        for img_rel, img_bytes in (
            (pair_rec.original_image_path, orig_png),
            (pair_rec.twin_image_path, twin_png),
        ):
            dst_img = output_dir / img_rel
            if not dst_img.exists():
                dst_img.write_bytes(img_bytes)

        for sc, sc_svg in ((orig_scene, orig_svg), (twin_scene, twin_svg)):
            if sc.scene_id not in scene_map:
                s_folder = scenes_dir / sc.scene_id
                s_folder.mkdir(parents=True, exist_ok=True)
                (s_folder / "scene.json").write_text(sc.to_json(indent=2), encoding="utf-8")
                (s_folder / "diagram.svg").write_text(sc_svg, encoding="utf-8")
                scene_map[sc.scene_id] = {
                    "scene_json": f"scenes/{sc.scene_id}/scene.json",
                    "diagram_svg": f"scenes/{sc.scene_id}/diagram.svg",
                }

        unique_tasks[orig_task.task_id] = orig_task
        unique_tasks[twin_task.task_id] = twin_task
        final_pairs.append(pair_rec)

    pairs_path = output_dir / "pairs.jsonl"
    tasks_out_path = output_dir / "tasks.jsonl"
    model_tasks_out_path = output_dir / "model_tasks.jsonl"
    rejected_path = output_dir / "rejected_pairs.jsonl"

    pairs_path.write_text(
        "\n".join(p.model_dump_json() for p in final_pairs) + "\n",
        encoding="utf-8",
    )
    ordered_tasks = list(unique_tasks.values())
    tasks_out_path.write_text(
        "\n".join(t.model_dump_json() for t in ordered_tasks) + "\n",
        encoding="utf-8",
    )

    # Shuffle model-facing tasks deterministically so paired tasks are never adjacent or linked
    model_tasks = [t.to_model_facing() for t in ordered_tasks]
    rng.shuffle(model_tasks)
    model_tasks_out_path.write_text(
        "\n".join(m.model_dump_json() for m in model_tasks) + "\n",
        encoding="utf-8",
    )
    rejected_path.write_text(
        "\n".join(r.model_dump_json() for r in rejected) + ("\n" if rejected else ""),
        encoding="utf-8",
    )

    dataset_id = f"twins_{hashlib.sha256(pairs_path.read_bytes()).hexdigest()[:12]}"
    manifest = TwinDatasetManifest(
        dataset_id=dataset_id,
        source_tasks_dataset_id=src_manifest.dataset_id,
        master_seed=master_seed,
        generation_config={
            "count": count,
            "quotas": {k.value: v for k, v in quotas.items()},
            "source_tasks_dir": str(tasks_dataset_dir.as_posix()),
        },
        relative_paths={
            "pairs_jsonl": "pairs.jsonl",
            "tasks_jsonl": "tasks.jsonl",
            "model_tasks_jsonl": "model_tasks.jsonl",
            "rejected_pairs_jsonl": "rejected_pairs.jsonl",
            "generation_report_json": "generation_report.json",
            "validation_report_json": "validation_report.json",
            "audit_gallery_html": "audit/gallery.html",
            "audit_report_md": "audit/audit_report.md",
        },
        checksums={
            "pairs_jsonl_sha256": _sha256_bytes(pairs_path.read_bytes()),
            "tasks_jsonl_sha256": _sha256_bytes(tasks_out_path.read_bytes()),
            "model_tasks_jsonl_sha256": _sha256_bytes(model_tasks_out_path.read_bytes()),
        },
        scene_map=scene_map,
    )
    (output_dir / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    # Audit gallery
    write_twin_audit_gallery(final_pairs, output_dir, dataset_id=dataset_id, max_items=15)

    # Validate exported twin dataset independently
    val_report = validate_twin_dataset(output_dir)
    (output_dir / "validation_report.json").write_text(
        val_report.model_dump_json(indent=2), encoding="utf-8"
    )

    cat_dist: dict[str, int] = {}
    op_dist: dict[str, int] = {}
    fam_dist: dict[str, int] = {}
    diff_dist: dict[str, int] = {}
    topo_dist: dict[str, int] = {}
    atype_dist: dict[str, int] = {}
    rel_dist: dict[str, int] = {}
    src_scenes: set[str] = set()

    for p in final_pairs:
        src_scenes.add(p.original_scene_id)
        cat_dist[p.pair_category.value] = cat_dist.get(p.pair_category.value, 0) + 1
        op_dist[p.intervention_operator.value] = op_dist.get(p.intervention_operator.value, 0) + 1
        fam_dist[p.question_family.value] = fam_dist.get(p.question_family.value, 0) + 1
        diff_dist[str(p.scene_difficulty)] = diff_dist.get(str(p.scene_difficulty), 0) + 1
        topo_dist[p.topology_family] = topo_dist.get(p.topology_family, 0) + 1
        atype_dist[p.answer_type.value] = atype_dist.get(p.answer_type.value, 0) + 1
        rel_dist[p.verified_answer_relationship.value] = (
            rel_dist.get(p.verified_answer_relationship.value, 0) + 1
        )

    gen_report = TwinGenerationReport(
        dataset_id=dataset_id,
        master_seed=master_seed,
        requested_count=count,
        total_candidates=total_candidates,
        accepted_count=len(final_pairs),
        rejected_count=len(rejected),
        solver_disagreement_count=solver_disagreements,
        unique_source_scenes=len(src_scenes),
        generation_duration_seconds=gen_duration,
        validation_duration_seconds=val_report.validation_duration_seconds,
        category_distribution=dict(sorted(cat_dist.items())),
        operator_distribution=dict(sorted(op_dist.items())),
        question_family_distribution=dict(sorted(fam_dist.items())),
        difficulty_distribution=dict(sorted(diff_dist.items())),
        topology_distribution=dict(sorted(topo_dist.items())),
        answer_type_distribution=dict(sorted(atype_dist.items())),
        answer_relationship_distribution=dict(sorted(rel_dist.items())),
        rejection_reasons=dict(sorted(rejection_reasons.items())),
    )
    (output_dir / "generation_report.json").write_text(
        gen_report.model_dump_json(indent=2), encoding="utf-8"
    )

    if not val_report.passed:
        raise TwinGenerationError(
            f"Exported twin dataset failed validation: {val_report.failure_reasons}"
        )

    return manifest, gen_report, val_report
