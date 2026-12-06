"""Independent twin-pair and dataset validation engine."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from flowtrace.counterfactual.diff import verify_semantic_and_layout_invariance
from flowtrace.counterfactual.visual_diff import compute_visual_diff
from flowtrace.reasoning.primary_solver import NetworkXSolver
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.schemas.counterfactual import (
    AnswerRelationship,
    CounterfactualPairRecord,
    PairCategory,
    TwinDatasetManifest,
    TwinValidationReport,
)
from flowtrace.schemas.question import BenchmarkTaskRecord
from flowtrace.schemas.scene import SceneGraph
from flowtrace.schemas.task import ModelFacingTask, compare_answers
from flowtrace.validation.scene_validator import validate_scene_bundle
from flowtrace.validation.task_validator import validate_task_bundle

_OPAQUE_PAIR_ID_RE = re.compile(r"^ftp_[0-9a-f]{12,16}$")
_OPAQUE_IMAGE_NAME_RE = re.compile(r"^images/img_[0-9a-f]{12,16}\.png$")
_FORBIDDEN_MODEL_KEYS = frozenset(
    {
        "reference_answer",
        "pair_id",
        "pair_category",
        "intervention_operator",
        "expected_answer_relationship",
        "verified_answer_relationship",
        "original_reference_answer",
        "twin_reference_answer",
        "scene_id",
        "seed",
        "question_spec",
        "primary_solver_result",
        "secondary_solver_result",
        "semantic_fingerprint",
    }
)


def validate_twin_pair(
    pair: CounterfactualPairRecord,
    orig_scene: SceneGraph,
    twin_scene: SceneGraph,
    orig_task: BenchmarkTaskRecord,
    twin_task: BenchmarkTaskRecord,
    *,
    orig_svg: str,
    twin_svg: str,
    orig_png: bytes,
    twin_png: bytes,
    twin_scene_validated: bool = False,
) -> list[str]:
    """Validate semantic, layout, solver, relationship, and visual invariants of a twin pair."""
    errors: list[str] = []

    if not _OPAQUE_PAIR_ID_RE.match(pair.pair_id):
        errors.append(f"non_opaque_pair_id: {pair.pair_id!r}")

    # Question wording & spec preservation
    if (
        orig_task.question_spec != pair.question_spec
        or twin_task.question_spec != pair.question_spec
    ):
        errors.append("question_spec_mismatch: original or twin question_spec drifted")
    if orig_task.question != pair.question or twin_task.question != pair.question:
        errors.append("question_wording_changed: original and twin questions must match")

    # Semantic & layout invariance checks
    sem_diff = verify_semantic_and_layout_invariance(
        orig_scene,
        twin_scene,
        pair_category=pair.pair_category,
        operator=pair.intervention_operator,
        target_id=pair.target_id,
    )
    if not sem_diff.layout_invariance_verified:
        errors.extend(f"layout_invariance_failed: {e}" for e in sem_diff.errors)
    if sem_diff.semantic_difference_count != pair.semantic_difference_count:
        errors.append(
            f"semantic_diff_count_mismatch: stored={pair.semantic_difference_count}, "
            f"computed={sem_diff.semantic_difference_count}"
        )
    errors.extend(sem_diff.errors if sem_diff.layout_invariance_verified else [])

    # Twin scene & rendering structural check
    if not twin_scene_validated:
        scene_val = validate_scene_bundle(twin_scene, twin_svg, twin_png)
        if not scene_val.passed:
            errors.extend(f"twin_scene_invalid: {e}" for e in scene_val.errors)

    # Task validation with independent dual-solver recomputation on both scenes
    orig_errs = validate_task_bundle(
        orig_task,
        orig_scene,
        svg_text=orig_svg,
        png_bytes=orig_png,
        png_verified=True,
        recompute_solvers=False,
    )
    twin_errs = validate_task_bundle(
        twin_task,
        twin_scene,
        svg_text=twin_svg,
        png_bytes=twin_png,
        png_verified=True,
        recompute_solvers=False,
    )
    errors.extend(f"orig_task_{e}" for e in orig_errs)
    errors.extend(f"twin_task_{e}" for e in twin_errs)

    primary = NetworkXSolver()
    secondary = NativePythonSolver()
    p_orig = primary.solve(orig_scene, pair.question_spec)
    s_orig = secondary.solve(orig_scene, pair.question_spec)
    p_twin = primary.solve(twin_scene, pair.question_spec)
    s_twin = secondary.solve(twin_scene, pair.question_spec)

    for label, res in (
        ("p_orig", p_orig),
        ("s_orig", s_orig),
        ("p_twin", p_twin),
        ("s_twin", s_twin),
    ):
        if not res.success:
            errors.append(f"solver_failed_{label}: {res.error}")

    if p_orig.success and s_orig.success and p_twin.success and s_twin.success:
        orig_agree = compare_answers(pair.answer_type, p_orig.answer, s_orig.answer)
        twin_agree = compare_answers(pair.answer_type, p_twin.answer, s_twin.answer)
        if not orig_agree:
            errors.append(f"solver_disagreement_original: {p_orig.answer!r} vs {s_orig.answer!r}")
        if not twin_agree:
            errors.append(f"solver_disagreement_twin: {p_twin.answer!r} vs {s_twin.answer!r}")

        if not compare_answers(pair.answer_type, p_orig.answer, pair.original_reference_answer):
            errors.append("original_reference_answer_mismatch")
        if not compare_answers(pair.answer_type, p_twin.answer, pair.twin_reference_answer):
            errors.append("twin_reference_answer_mismatch")

        answers_equal = compare_answers(pair.answer_type, p_orig.answer, p_twin.answer)
        actual_rel = AnswerRelationship.PRESERVED if answers_equal else AnswerRelationship.CHANGED
        if actual_rel != pair.expected_answer_relationship:
            errors.append(
                f"answer_relationship_mismatch: "
                f"expected={pair.expected_answer_relationship.value}, "
                f"actual={actual_rel.value}"
            )
        if actual_rel != pair.verified_answer_relationship:
            errors.append("verified_answer_relationship_mismatch")

    # Visual difference check
    vdiff, v_errs = compute_visual_diff(
        orig_scene,
        orig_png,
        twin_png,
        pair_category=pair.pair_category,
        operator=pair.intervention_operator,
        target_id=pair.target_id,
    )
    errors.extend(v_errs)

    if pair.pair_category == PairCategory.APPEARANCE_ONLY and vdiff.changed_pixel_count <= 0:
        errors.append("appearance_twin_no_visual_diff")

    return list(dict.fromkeys(errors))


def validate_twin_dataset(dataset_dir: Path) -> TwinValidationReport:
    """Independently validate an exported Phase 04 counterfactual twin dataset."""
    start = time.perf_counter()
    manifest_path = dataset_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Twin manifest not found: {manifest_path}")

    manifest = TwinDatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    pairs_path = dataset_dir / manifest.relative_paths.get("pairs_jsonl", "pairs.jsonl")
    tasks_path = dataset_dir / manifest.relative_paths.get("tasks_jsonl", "tasks.jsonl")
    model_tasks_path = dataset_dir / manifest.relative_paths.get(
        "model_tasks_jsonl", "model_tasks.jsonl"
    )

    for req in (pairs_path, tasks_path, model_tasks_path):
        if not req.is_file():
            raise FileNotFoundError(f"Required dataset file not found: {req}")

    tasks_by_id: dict[str, BenchmarkTaskRecord] = {}
    for line in tasks_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rec = BenchmarkTaskRecord.model_validate_json(line)
            tasks_by_id[rec.task_id] = rec

    failure_reasons: dict[str, int] = {}
    invalid_pair_ids: list[str] = []
    disagreements = 0

    def _rec(msg: str) -> None:
        key = msg.split(":")[0]
        failure_reasons[key] = failure_reasons.get(key, 0) + 1

    # Verify model_tasks.jsonl zero leakage & opaque filenames
    model_ids: set[str] = set()
    for line in model_tasks_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        leaked = sorted(set(raw.keys()) & _FORBIDDEN_MODEL_KEYS)
        if leaked:
            _rec(f"model_export_leakage: {leaked}")
        mt = ModelFacingTask.model_validate(raw)
        model_ids.add(mt.task_id)
        if not _OPAQUE_IMAGE_NAME_RE.match(mt.image_path):
            _rec(f"non_opaque_model_image_path: {mt.image_path}")

    if set(tasks_by_id.keys()) != model_ids:
        _rec("model_export_task_id_mismatch")

    scene_cache: dict[str, tuple[SceneGraph, str]] = {}
    img_cache: dict[str, bytes] = {}
    validated_twin_scenes: set[str] = set()

    def _get_scene(sid: str) -> tuple[SceneGraph, str]:
        if sid not in scene_cache:
            entry = manifest.scene_map[sid]
            s = SceneGraph.from_json(
                (dataset_dir / entry["scene_json"]).read_text(encoding="utf-8")
            )
            svg = (dataset_dir / entry["diagram_svg"]).read_text(encoding="utf-8")
            scene_cache[sid] = (s, svg)
        return scene_cache[sid]

    def _get_img(rel_path: str) -> bytes:
        if rel_path not in img_cache:
            img_cache[rel_path] = (dataset_dir / rel_path).read_bytes()
        return img_cache[rel_path]

    pair_lines = [ln for ln in pairs_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for line in pair_lines:
        pair = CounterfactualPairRecord.model_validate_json(line)
        errs: list[str] = []

        orig_task = tasks_by_id.get(pair.original_task_id)
        twin_task = tasks_by_id.get(pair.twin_task_id)
        if orig_task is None or twin_task is None:
            errs.append("missing_pair_task_in_tasks_jsonl")
        elif (
            pair.original_scene_id not in manifest.scene_map
            or pair.twin_scene_id not in manifest.scene_map
        ):
            errs.append("missing_scene_in_manifest")
        elif (
            not (dataset_dir / pair.original_image_path).is_file()
            or not (dataset_dir / pair.twin_image_path).is_file()
        ):
            errs.append("missing_pair_image_file")
        else:
            orig_scene, orig_svg = _get_scene(pair.original_scene_id)
            twin_scene, twin_svg = _get_scene(pair.twin_scene_id)
            orig_png = _get_img(pair.original_image_path)
            twin_png = _get_img(pair.twin_image_path)
            twin_key = f"{pair.twin_scene_id}:{pair.twin_image_path}"
            errs.extend(
                validate_twin_pair(
                    pair,
                    orig_scene,
                    twin_scene,
                    orig_task,
                    twin_task,
                    orig_svg=orig_svg,
                    twin_svg=twin_svg,
                    orig_png=orig_png,
                    twin_png=twin_png,
                    twin_scene_validated=(twin_key in validated_twin_scenes),
                )
            )
            if not any(e.startswith("twin_scene_invalid") for e in errs):
                validated_twin_scenes.add(twin_key)

        if errs:
            invalid_pair_ids.append(pair.pair_id)
            for err in errs:
                _rec(err)
                if err.startswith("solver_disagreement"):
                    disagreements += 1

    total = len(pair_lines)
    invalid = len(invalid_pair_ids)
    valid = max(0, total - invalid)
    duration = round(time.perf_counter() - start, 3)
    passed = invalid == 0 and len(failure_reasons) == 0

    return TwinValidationReport(
        dataset_id=manifest.dataset_id,
        passed=passed,
        total_pairs=total,
        valid_pairs=valid,
        invalid_pairs=invalid,
        solver_disagreement_count=disagreements,
        validation_duration_seconds=duration,
        failure_reasons=dict(sorted(failure_reasons.items())),
        invalid_pair_ids=invalid_pair_ids,
    )
