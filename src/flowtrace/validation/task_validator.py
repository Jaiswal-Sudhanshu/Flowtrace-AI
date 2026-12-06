"""Independent task-level and dataset-level validation engine."""

from __future__ import annotations

import io
import json
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageStat

from flowtrace.reasoning.primary_solver import NetworkXSolver, is_reachable, unique_shortest_path
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    GraphMode,
    QuestionFamily,
    TaskDatasetManifest,
    TaskValidationReport,
)
from flowtrace.schemas.scene import ComponentType, SceneGraph
from flowtrace.schemas.task import AnswerType, ModelFacingTask, compare_answers

_OPAQUE_TASK_ID_RE = re.compile(r"^ft_[0-9a-f]{12,16}$")
_FORBIDDEN_MODEL_EXPORT_KEYS = frozenset(
    {
        "reference_answer",
        "scene_id",
        "seed",
        "question_spec",
        "primary_solver_result",
        "secondary_solver_result",
        "semantic_fingerprint",
        "validation_status",
        "generation_metadata",
    }
)


def _extract_svg_component_ids(svg_text: str) -> set[str]:
    root = ET.fromstring(svg_text)
    ids: set[str] = set()
    for elem in root.iter():
        cid = elem.attrib.get("data-component-id")
        if cid is not None:
            ids.add(cid)
    return ids


def validate_task_bundle(
    task: BenchmarkTaskRecord,
    scene: SceneGraph,
    *,
    svg_text: str | None = None,
    svg_component_ids: set[str] | None = None,
    png_bytes: bytes | None = None,
    png_verified: bool = False,
    recompute_solvers: bool = True,
) -> list[str]:
    """Validate a single BenchmarkTaskRecord against its SceneGraph and rendered artifacts.

    Returns a list of structured failure messages (empty list indicates VALID).
    """
    errors: list[str] = []
    spec = task.question_spec
    cmap = scene.component_map()

    if task.scene_id != scene.scene_id:
        errors.append(
            f"scene_id_mismatch: task={task.scene_id!r} != scene={scene.scene_id!r}"
        )

    if spec.question_family != task.question_family:
        errors.append("question_family_mismatch: spec.question_family != task.question_family")

    if spec.answer_type != task.answer_type:
        errors.append("answer_type_mismatch: spec.answer_type != task.answer_type")

    # Referenced component existence
    referenced_ids: list[str] = []
    if spec.source_id is not None:
        referenced_ids.append(spec.source_id)
    if spec.target_id is not None:
        referenced_ids.append(spec.target_id)
    referenced_ids.extend(spec.relevant_component_ids)

    missing_in_scene = sorted({cid for cid in referenced_ids if cid not in cmap})
    if missing_in_scene:
        errors.append(f"invalid_component_reference: missing in scene: {missing_in_scene}")

    # Visual evidence checks
    if svg_component_ids is None and svg_text is not None:
        try:
            svg_component_ids = _extract_svg_component_ids(svg_text)
        except ET.ParseError as exc:
            errors.append(f"invalid_svg_xml: {exc}")
            svg_component_ids = set()

    if svg_component_ids is not None:
        missing_in_svg = sorted({cid for cid in referenced_ids if cid not in svg_component_ids})
        if missing_in_svg:
            errors.append(f"missing_visual_evidence: absent in SVG: {missing_in_svg}")

    if png_bytes is not None and not png_verified:
        try:
            with Image.open(io.BytesIO(png_bytes)) as im_v:
                im_v.verify()
            with Image.open(io.BytesIO(png_bytes)) as im:
                rgb = im.convert("RGB")
                if im.size[0] <= 0 or im.size[1] <= 0 or sum(ImageStat.Stat(rgb).stddev) <= 1.0:
                    errors.append("invalid_png_image: zero size or blank image")
        except Exception as exc:
            errors.append(f"invalid_png_image: {exc}")

    # No answer leakage checks
    if not _OPAQUE_TASK_ID_RE.match(task.task_id):
        errors.append(f"non_opaque_task_id: {task.task_id!r}")

    if task.answer_type == AnswerType.COMPONENT_ID and isinstance(task.reference_answer, str):
        if task.reference_answer in task.question or task.reference_answer in task.image_path:
            errors.append("answer_leakage: component answer appears in question or image_path")

    # Eligibility & ambiguity checks
    if not missing_in_scene:
        fam = task.question_family
        if fam == QuestionFamily.STATE_RECOGNITION:
            cid = spec.target_id or (
                spec.relevant_component_ids[0] if spec.relevant_component_ids else ""
            )
            if not cid or cmap[cid].component_type not in (
                ComponentType.VALVE,
                ComponentType.PUMP,
                ComponentType.CHECK_VALVE,
                ComponentType.FILTER,
            ):
                errors.append(f"ineligible_state_recognition: component {cid!r} lacks state glyph")
        elif fam == QuestionFamily.CRITICAL_COMPONENT:
            if not spec.source_id or not spec.target_id:
                errors.append("invalid_question_spec: CRITICAL_COMPONENT needs source and target")
            elif not is_reachable(scene, spec.source_id, spec.target_id, operational=True):
                errors.append("ineligible_critical_component: target not currently reachable")
        elif fam == QuestionFamily.UNIQUE_SHORTEST_PATH:
            if not spec.source_id or not spec.target_id:
                errors.append("invalid_question_spec: UNIQUE_SHORTEST_PATH needs source and target")
            else:
                path, sp_count = unique_shortest_path(
                    scene,
                    spec.source_id,
                    spec.target_id,
                    operational=(spec.graph_mode == GraphMode.OPERATIONAL),
                )
                if path is None or sp_count != 1:
                    errors.append(f"ambiguous_shortest_path: count={sp_count}")

    # Dual independent solver recomputation & agreement checks
    if recompute_solvers and not missing_in_scene:
        primary = NetworkXSolver().solve(scene, spec)
        secondary = NativePythonSolver().solve(scene, spec)

        if not primary.success:
            errors.append(f"primary_solver_failed: {primary.error}")
        if not secondary.success:
            errors.append(f"secondary_solver_failed: {secondary.error}")

        if primary.success and secondary.success:
            solvers_agree = compare_answers(
                task.answer_type, primary.answer, secondary.answer
            ) and compare_answers(task.answer_type, secondary.answer, primary.answer)
            if not solvers_agree:
                errors.append(
                    f"solver_disagreement: primary={primary.answer!r}, "
                    f"secondary={secondary.answer!r}"
                )

            matches_stored = compare_answers(
                task.answer_type, primary.answer, task.reference_answer
            )
            if not matches_stored:
                errors.append(
                    f"reference_answer_mismatch: stored={task.reference_answer!r}, "
                    f"recomputed={primary.answer!r}"
                )

    return errors


def validate_task_dataset(dataset_dir: Path) -> TaskValidationReport:
    """Independently validate an exported Phase 03 task dataset directory.

    Recomputes answers for every task using both primary (NetworkX) and secondary
    (native Python) solvers from stored `scene.json` files and checks model-facing
    exports for zero ground-truth leakage.
    """
    start = time.perf_counter()
    manifest_path = dataset_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Dataset manifest not found: {manifest_path}")

    manifest = TaskDatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    tasks_path = dataset_dir / manifest.relative_paths.get("tasks_jsonl", "tasks.jsonl")
    model_tasks_path = dataset_dir / manifest.relative_paths.get(
        "model_tasks_jsonl", "model_tasks.jsonl"
    )
    if not tasks_path.is_file():
        raise FileNotFoundError(f"Tasks file not found: {tasks_path}")
    if not model_tasks_path.is_file():
        raise FileNotFoundError(f"Model-facing tasks file not found: {model_tasks_path}")

    raw_task_lines = [
        ln for ln in tasks_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]
    raw_model_lines = [
        ln for ln in model_tasks_path.read_text(encoding="utf-8").splitlines() if ln.strip()
    ]

    failure_reasons: dict[str, int] = {}
    invalid_task_ids: list[str] = []
    solver_disagreements = 0

    def _record_reason(msg: str) -> None:
        key = msg.split(":")[0]
        failure_reasons[key] = failure_reasons.get(key, 0) + 1

    # Load and verify model_tasks.jsonl for strict leakage prevention
    model_tasks_by_id: dict[str, ModelFacingTask] = {}
    for idx, line in enumerate(raw_model_lines):
        raw_obj = json.loads(line)
        leaked_keys = sorted(set(raw_obj.keys()) & _FORBIDDEN_MODEL_EXPORT_KEYS)
        if leaked_keys:
            _record_reason(f"model_export_leakage: {leaked_keys}")
        mt = ModelFacingTask.model_validate(raw_obj)
        model_tasks_by_id[mt.task_id] = mt
        if idx < 0:  # pragma: no cover
            pass

    # Cache scenes, SVG component IDs, and PNG verification per scene_id
    scene_cache: dict[str, SceneGraph] = {}
    svg_id_cache: dict[str, set[str] | None] = {}
    png_verified_cache: set[str] = set()
    seen_fps: set[str] = set()

    for line in raw_task_lines:
        task = BenchmarkTaskRecord.model_validate_json(line)
        task_errors: list[str] = []

        if task.semantic_fingerprint in seen_fps:
            task_errors.append("semantic_duplicate: duplicate fingerprint in tasks.jsonl")
        seen_fps.add(task.semantic_fingerprint)

        # Check model_tasks.jsonl alignment
        mt = model_tasks_by_id.get(task.task_id)
        if mt is None:
            task_errors.append("missing_model_facing_entry: absent in model_tasks.jsonl")
        elif (
            mt.image_path != task.image_path
            or mt.question != task.question
            or mt.answer_type != task.answer_type
        ):
            task_errors.append("model_facing_mismatch: fields differ from internal task")

        # Load referenced scene and image
        scene_entry = manifest.scene_map.get(task.scene_id)
        if scene_entry is None:
            task_errors.append(f"missing_scene_in_manifest: {task.scene_id}")
        else:
            if task.scene_id not in scene_cache:
                s_path = dataset_dir / scene_entry["scene_json"]
                if not s_path.is_file():
                    task_errors.append(f"missing_scene_json: {s_path}")
                else:
                    scene_cache[task.scene_id] = SceneGraph.from_json(
                        s_path.read_text(encoding="utf-8")
                    )

                svg_rel = scene_entry.get("diagram_svg")
                if svg_rel and (dataset_dir / svg_rel).is_file():
                    try:
                        svg_id_cache[task.scene_id] = _extract_svg_component_ids(
                            (dataset_dir / svg_rel).read_text(encoding="utf-8")
                        )
                    except ET.ParseError:
                        svg_id_cache[task.scene_id] = set()
                else:
                    svg_id_cache[task.scene_id] = None

            img_path = dataset_dir / task.image_path
            if not img_path.is_file():
                task_errors.append(f"missing_image_file: {task.image_path}")
            else:
                png_bytes = (
                    img_path.read_bytes() if task.scene_id not in png_verified_cache else None
                )
                if task.scene_id in scene_cache:
                    bundle_errs = validate_task_bundle(
                        task,
                        scene_cache[task.scene_id],
                        svg_component_ids=svg_id_cache.get(task.scene_id),
                        png_bytes=png_bytes,
                        png_verified=(task.scene_id in png_verified_cache),
                        recompute_solvers=True,
                    )
                    if png_bytes is not None and not any(
                        e.startswith("invalid_png_image") for e in bundle_errs
                    ):
                        png_verified_cache.add(task.scene_id)
                    task_errors.extend(bundle_errs)

        if task_errors:
            invalid_task_ids.append(task.task_id)
            for err in task_errors:
                _record_reason(err)
                if err.startswith("solver_disagreement"):
                    solver_disagreements += 1

    if len(raw_model_lines) != len(raw_task_lines):
        _record_reason("model_export_count_mismatch: line counts differ")

    total = len(raw_task_lines)
    invalid_count = len(invalid_task_ids)
    valid_count = max(0, total - invalid_count)
    duration = round(time.perf_counter() - start, 3)
    passed = (
        invalid_count == 0
        and len(failure_reasons) == 0
        and len(raw_model_lines) == len(raw_task_lines)
    )

    return TaskValidationReport(
        dataset_id=manifest.dataset_id,
        passed=passed,
        total_tasks=total,
        valid_tasks=valid_count,
        invalid_tasks=invalid_count,
        solver_disagreement_count=solver_disagreements,
        validation_duration_seconds=duration,
        failure_reasons=dict(sorted(failure_reasons.items())),
        invalid_task_ids=invalid_task_ids,
    )
