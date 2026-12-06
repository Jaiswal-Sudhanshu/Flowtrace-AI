"""Candidate question generation, eligibility filtering, and benchmark dataset export."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageStat

from flowtrace.reasoning.primary_solver import (
    NetworkXSolver,
    build_physical_graph,
    has_alternative_simple_routes,
    is_reachable,
    unique_shortest_path,
)
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.schemas.generation import DatasetManifest
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    CandidateAccounting,
    GraphMode,
    QuestionFamily,
    QuestionSpec,
    RejectedTaskRecord,
    TaskDatasetManifest,
    TaskGenerationReport,
    TaskValidationReport,
)
from flowtrace.schemas.scene import ComponentState, ComponentType, SceneGraph
from flowtrace.schemas.task import (
    UNREACHABLE_SENTINEL,
    AnswerType,
    ValidationStatus,
    compare_answers,
)
from flowtrace.seed import SeedContext
from flowtrace.tasks.complexity import compute_task_complexity
from flowtrace.tasks.templates import (
    build_response_format_instructions,
    compute_opaque_task_id,
    compute_semantic_fingerprint,
    render_question_text,
)
from flowtrace.validation.task_validator import validate_task_bundle, validate_task_dataset


class TaskGenerationError(RuntimeError):
    """Raised when benchmark task generation cannot complete or would overwrite data."""


@dataclass(frozen=True, slots=True)
class _SceneRecord:
    folder_name: str
    scene_id: str
    topology_family: str
    difficulty: int
    theme: str
    scene: SceneGraph
    scene_json_path: Path
    svg_path: Path
    png_path: Path


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_and_generate_specs_for_scene(
    scene: SceneGraph,
    *,
    allowed_families: set[QuestionFamily] | None = None,
) -> tuple[list[QuestionSpec], int]:
    """Generate eligible `QuestionSpec` candidates and count skipped ineligible slots."""
    g_phys = build_physical_graph(scene)
    sources = sorted(
        c.component_id for c in scene.components if c.component_type == ComponentType.SOURCE_TANK
    )
    dests = sorted(
        c.component_id
        for c in scene.components
        if c.component_type == ComponentType.DESTINATION_TANK
    )
    specs: list[QuestionSpec] = []
    ineligible_count = 0

    def want(fam: QuestionFamily) -> bool:
        return allowed_families is None or fam in allowed_families

    # 1. Component counting (all types present + optional state-filtered counts)
    if want(QuestionFamily.COMPONENT_COUNTING):
        present_types = sorted({c.component_type for c in scene.components}, key=lambda t: t.value)
        for ctype in present_types:
            if ctype == ComponentType.JUNCTION:
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.COMPONENT_COUNTING,
                        graph_mode=GraphMode.SCENE,
                        answer_type=AnswerType.INTEGER,
                        parameters={"component_type": ctype.value, "state": None},
                        template_id="count_total_v1",
                    )
                )
            else:
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.COMPONENT_COUNTING,
                        graph_mode=GraphMode.SCENE,
                        answer_type=AnswerType.INTEGER,
                        parameters={"component_type": ctype.value, "state": None},
                        template_id="count_total_v1",
                    )
                )
                if ctype == ComponentType.VALVE:
                    specs.append(
                        QuestionSpec(
                            question_family=QuestionFamily.COMPONENT_COUNTING,
                            graph_mode=GraphMode.SCENE,
                            answer_type=AnswerType.INTEGER,
                            parameters={
                                "component_type": ctype.value,
                                "state": ComponentState.CLOSED.value,
                            },
                            template_id="count_state_v1",
                        )
                    )
                elif ctype == ComponentType.PUMP:
                    specs.append(
                        QuestionSpec(
                            question_family=QuestionFamily.COMPONENT_COUNTING,
                            graph_mode=GraphMode.SCENE,
                            answer_type=AnswerType.INTEGER,
                            parameters={
                                "component_type": ctype.value,
                                "state": ComponentState.ON.value,
                            },
                            template_id="count_state_v1",
                        )
                    )

    # 2. State recognition (stateful components with visible state markers)
    if want(QuestionFamily.STATE_RECOGNITION):
        stateful = [
            c
            for c in scene.components
            if c.component_type
            in (
                ComponentType.VALVE,
                ComponentType.PUMP,
                ComponentType.CHECK_VALVE,
                ComponentType.FILTER,
            )
        ]
        for comp in stateful:
            if comp.component_type == ComponentType.VALVE:
                choices = (
                    ["open", "closed"]
                    if comp.state in (ComponentState.OPEN, ComponentState.CLOSED)
                    else ["open", "closed", "fault"]
                )
            elif comp.component_type == ComponentType.PUMP:
                choices = (
                    ["on", "off"]
                    if comp.state in (ComponentState.ON, ComponentState.OFF)
                    else ["on", "off", "fault"]
                )
            else:
                choices = ["active", "blocked"]
            specs.append(
                QuestionSpec(
                    question_family=QuestionFamily.STATE_RECOGNITION,
                    graph_mode=GraphMode.SCENE,
                    answer_type=AnswerType.CATEGORICAL,
                    target_id=comp.component_id,
                    relevant_component_ids=[comp.component_id],
                    parameters={
                        "component_type": comp.component_type.value,
                        "allowed_choices": choices,
                    },
                    template_id="state_v1",
                )
            )

    # 3. Direct connectivity (nodes with non-empty upstream or downstream neighbors)
    if want(QuestionFamily.DIRECT_CONNECTIVITY):
        for comp in scene.components:
            cid = comp.component_id
            if g_phys.out_degree(cid) >= 1:
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.DIRECT_CONNECTIVITY,
                        graph_mode=GraphMode.PHYSICAL,
                        answer_type=AnswerType.COMPONENT_SET,
                        source_id=cid,
                        relevant_component_ids=[cid],
                        parameters={
                            "direction": "downstream",
                            "source_type": comp.component_type.value,
                        },
                        template_id="direct_down_v1",
                    )
                )
            else:
                ineligible_count += 1
            if g_phys.in_degree(cid) >= 1 and (
                g_phys.in_degree(cid) > 1 or comp.component_type == ComponentType.DESTINATION_TANK
            ):
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.DIRECT_CONNECTIVITY,
                        graph_mode=GraphMode.PHYSICAL,
                        answer_type=AnswerType.COMPONENT_SET,
                        source_id=cid,
                        relevant_component_ids=[cid],
                        parameters={
                            "direction": "upstream",
                            "source_type": comp.component_type.value,
                        },
                        template_id="direct_up_v1",
                    )
                )
            else:
                ineligible_count += 1

    # 4 & 5. Physical and Operational reachability from each source tank
    if dests:
        for src in sources:
            if want(QuestionFamily.PHYSICAL_REACHABILITY):
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.PHYSICAL_REACHABILITY,
                        graph_mode=GraphMode.PHYSICAL,
                        answer_type=AnswerType.COMPONENT_SET,
                        source_id=src,
                        relevant_component_ids=[src, *dests],
                        parameters={},
                        template_id="phys_reach_v1",
                    )
                )
            if want(QuestionFamily.OPERATIONAL_REACHABILITY):
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.OPERATIONAL_REACHABILITY,
                        graph_mode=GraphMode.OPERATIONAL,
                        answer_type=AnswerType.COMPONENT_SET,
                        source_id=src,
                        relevant_component_ids=[src, *dests],
                        parameters={},
                        template_id="op_reach_v1",
                    )
                )

    # 6, 7, 8, 11. Pairwise source -> destination specs
    for src in sources:
        for dst in dests:
            phys_ok = is_reachable(scene, src, dst, operational=False)
            if not phys_ok:
                for pfam in (
                    QuestionFamily.MULTI_HOP_PATH,
                    QuestionFamily.ALTERNATIVE_ROUTING,
                    QuestionFamily.CRITICAL_COMPONENT,
                    QuestionFamily.UNIQUE_SHORTEST_PATH,
                ):
                    if want(pfam):
                        ineligible_count += 1
                continue

            if want(QuestionFamily.MULTI_HOP_PATH):
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.MULTI_HOP_PATH,
                        graph_mode=GraphMode.OPERATIONAL,
                        answer_type=AnswerType.HOP_COUNT,
                        source_id=src,
                        target_id=dst,
                        relevant_component_ids=[src, dst],
                        parameters={},
                        template_id="min_hops_v1",
                    )
                )

            if want(QuestionFamily.ALTERNATIVE_ROUTING):
                if has_alternative_simple_routes(scene, src, dst, operational=False, min_routes=2):
                    specs.append(
                        QuestionSpec(
                            question_family=QuestionFamily.ALTERNATIVE_ROUTING,
                            graph_mode=GraphMode.OPERATIONAL,
                            answer_type=AnswerType.BOOLEAN,
                            source_id=src,
                            target_id=dst,
                            relevant_component_ids=[src, dst],
                            parameters={"min_routes": 2},
                            template_id="alt_route_v1",
                        )
                    )
                else:
                    ineligible_count += 1

            op_ok = is_reachable(scene, src, dst, operational=True)
            if want(QuestionFamily.CRITICAL_COMPONENT):
                if op_ok:
                    open_valves = [
                        c
                        for c in scene.components
                        if c.component_type == ComponentType.VALVE
                        and c.state == ComponentState.OPEN
                    ]
                    on_pumps = [
                        c
                        for c in scene.components
                        if c.component_type == ComponentType.PUMP and c.state == ComponentState.ON
                    ]
                    if open_valves:
                        specs.append(
                            QuestionSpec(
                                question_family=QuestionFamily.CRITICAL_COMPONENT,
                                graph_mode=GraphMode.OPERATIONAL,
                                answer_type=AnswerType.COMPONENT_SET,
                                source_id=src,
                                target_id=dst,
                                relevant_component_ids=[src, dst],
                                parameters={"candidate_type": ComponentType.VALVE.value},
                                template_id="crit_valve_v1",
                            )
                        )
                    else:
                        ineligible_count += 1
                    if on_pumps:
                        specs.append(
                            QuestionSpec(
                                question_family=QuestionFamily.CRITICAL_COMPONENT,
                                graph_mode=GraphMode.OPERATIONAL,
                                answer_type=AnswerType.COMPONENT_SET,
                                source_id=src,
                                target_id=dst,
                                relevant_component_ids=[src, dst],
                                parameters={"candidate_type": ComponentType.PUMP.value},
                                template_id="crit_pump_v1",
                            )
                        )
                    else:
                        ineligible_count += 1
                else:
                    ineligible_count += 2

            if want(QuestionFamily.UNIQUE_SHORTEST_PATH):
                if op_ok:
                    path, count = unique_shortest_path(scene, src, dst, operational=True)
                    if path is not None and count == 1 and len(path) >= 3:
                        specs.append(
                            QuestionSpec(
                                question_family=QuestionFamily.UNIQUE_SHORTEST_PATH,
                                graph_mode=GraphMode.OPERATIONAL,
                                answer_type=AnswerType.COMPONENT_PATH,
                                source_id=src,
                                target_id=dst,
                                relevant_component_ids=[src, dst],
                                parameters={},
                                template_id="unique_path_v1",
                            )
                        )
                    else:
                        ineligible_count += 1
                else:
                    ineligible_count += 1

    # 9. Directed cycle detection (physical and operational)
    if want(QuestionFamily.DIRECTED_CYCLE_DETECTION):
        for mode in (GraphMode.PHYSICAL, GraphMode.OPERATIONAL):
            specs.append(
                QuestionSpec(
                    question_family=QuestionFamily.DIRECTED_CYCLE_DETECTION,
                    graph_mode=mode,
                    answer_type=AnswerType.BOOLEAN,
                    relevant_component_ids=[],
                    parameters={},
                    template_id=f"cycle_{mode.value}_v1",
                )
            )

    # 10. Upstream dependency (when >= 2 source tanks exist)
    if want(QuestionFamily.UPSTREAM_DEPENDENCY):
        if len(sources) >= 2:
            for dst in dests:
                specs.append(
                    QuestionSpec(
                        question_family=QuestionFamily.UPSTREAM_DEPENDENCY,
                        graph_mode=GraphMode.OPERATIONAL,
                        answer_type=AnswerType.COMPONENT_SET,
                        target_id=dst,
                        relevant_component_ids=[dst, *sources],
                        parameters={},
                        template_id="upstream_src_v1",
                    )
                )
        else:
            ineligible_count += len(dests)

    return specs, ineligible_count


def generate_eligible_specs_for_scene(
    scene: SceneGraph,
    *,
    allowed_families: set[QuestionFamily] | None = None,
) -> list[QuestionSpec]:
    """Generate eligible, unambiguous candidate QuestionSpecs for a validated SceneGraph."""
    specs, _ = count_and_generate_specs_for_scene(scene, allowed_families=allowed_families)
    return specs


def _load_scene_records(
    scenes_dir: Path,
    *,
    difficulty_filter: int | None = None,
) -> tuple[DatasetManifest, list[_SceneRecord]]:
    manifest_path = scenes_dir / "manifest.json"
    if not manifest_path.is_file():
        raise TaskGenerationError(f"Scene dataset manifest not found: {manifest_path}")

    manifest = DatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    records: list[_SceneRecord] = []
    for entry in manifest.scenes:
        if difficulty_filter is not None and entry.difficulty != difficulty_filter:
            continue
        s_path = scenes_dir / entry.relative_paths["scene_json"]
        svg_path = scenes_dir / entry.relative_paths["diagram_svg"]
        png_path = scenes_dir / entry.relative_paths["diagram_png"]
        if not s_path.is_file() or not svg_path.is_file() or not png_path.is_file():
            raise TaskGenerationError(
                f"Scene {entry.scene_id} is missing required files under {scenes_dir}."
            )
        scene = SceneGraph.from_json(s_path.read_text(encoding="utf-8"))
        records.append(
            _SceneRecord(
                folder_name=s_path.parent.name,
                scene_id=scene.scene_id,
                topology_family=entry.topology_family.value,
                difficulty=entry.difficulty,
                theme=entry.theme.value,
                scene=scene,
                scene_json_path=s_path,
                svg_path=svg_path,
                png_path=png_path,
            )
        )
    if not records:
        raise TaskGenerationError("No eligible scenes found in source scene dataset.")
    return manifest, records


def _select_balanced_tasks(
    candidates: list[BenchmarkTaskRecord],
    target_count: int,
    seed: int,
    salt: str,
) -> list[BenchmarkTaskRecord]:
    """Select a diverse, family-balanced and boolean-balanced subset of `target_count` tasks."""
    if len(candidates) < target_count:
        raise TaskGenerationError(
            f"Requested {target_count} tasks, but only {len(candidates)} valid unique candidates "
            "were generated from the source scenes."
        )

    rng = SeedContext(base_seed=seed, salt=salt).python_rng("task_selection")
    by_family: dict[QuestionFamily, list[BenchmarkTaskRecord]] = {}
    for rec in candidates:
        by_family.setdefault(rec.question_family, []).append(rec)

    # Within each family, shuffle deterministically and construct a balanced primary bucket
    # (limiting majority-class dominance on booleans, empty sets, and UNREACHABLE hops),
    # keeping overflow items in a secondary fallback pool if needed to satisfy target_count.
    primary_buckets: dict[QuestionFamily, list[BenchmarkTaskRecord]] = {}
    fallback_buckets: dict[QuestionFamily, list[BenchmarkTaskRecord]] = {}
    for fam, items in sorted(by_family.items(), key=lambda kv: kv[0].value):
        items_copy = list(items)
        rng.shuffle(items_copy)
        if not items_copy:
            primary_buckets[fam] = []
            fallback_buckets[fam] = []
            continue

        atype = items_copy[0].answer_type
        if atype == AnswerType.BOOLEAN:
            trues = [t for t in items_copy if t.reference_answer is True]
            falses = [t for t in items_copy if t.reference_answer is False]
            minority, majority = (trues, falses) if len(trues) <= len(falses) else (falses, trues)
            cap = max(6, len(minority) * 2)
            kept_maj = majority[:cap]
            overflow_maj = majority[cap:]
            merged: list[BenchmarkTaskRecord] = []
            for i in range(max(len(minority), len(kept_maj))):
                if i < len(minority):
                    merged.append(minority[i])
                if i < len(kept_maj):
                    merged.append(kept_maj[i])
            primary_buckets[fam] = merged
            fallback_buckets[fam] = overflow_maj
        elif atype == AnswerType.HOP_COUNT:
            ints = [t for t in items_copy if isinstance(t.reference_answer, int)]
            unreach = [t for t in items_copy if t.reference_answer == UNREACHABLE_SENTINEL]
            cap = max(6, len(ints) * 2)
            kept_u = unreach[:cap]
            merged = []
            for i in range(max(len(ints), len(kept_u))):
                if i < len(ints):
                    merged.append(ints[i])
                if i < len(kept_u):
                    merged.append(kept_u[i])
            primary_buckets[fam] = merged
            fallback_buckets[fam] = unreach[cap:]
        elif atype == AnswerType.COMPONENT_SET:
            non_empty = [t for t in items_copy if t.reference_answer]
            empty = [t for t in items_copy if not t.reference_answer]
            cap = max(4, len(non_empty))
            primary_buckets[fam] = non_empty + empty[:cap]
            fallback_buckets[fam] = empty[cap:]
        else:
            primary_buckets[fam] = items_copy
            fallback_buckets[fam] = []

    selected: list[BenchmarkTaskRecord] = []
    selected_ids: set[str] = set()
    families = sorted(primary_buckets.keys(), key=lambda f: f.value)

    for buckets in (primary_buckets, fallback_buckets):
        cursors = {f: 0 for f in families}
        while len(selected) < target_count:
            progressed = False
            for fam in families:
                if len(selected) >= target_count:
                    break
                bucket = buckets[fam]
                idx = cursors[fam]
                while idx < len(bucket) and bucket[idx].task_id in selected_ids:
                    idx += 1
                if idx < len(bucket):
                    chosen = bucket[idx]
                    selected.append(chosen)
                    selected_ids.add(chosen.task_id)
                    cursors[fam] = idx + 1
                    progressed = True
            if not progressed:
                break

    return selected


def generate_benchmark_tasks(
    *,
    scenes_dir: Path,
    output_dir: Path,
    count: int,
    master_seed: int,
    families: list[QuestionFamily] | None = None,
    difficulty: int | None = None,
    overwrite: bool = False,
    salt: str = "flowtrace-v1",
) -> tuple[TaskDatasetManifest, TaskGenerationReport, TaskValidationReport]:
    """Generate, dual-solve, validate, and export a Phase 03 benchmark task dataset."""
    if count <= 0:
        raise TaskGenerationError(f"count must be a positive integer, got {count}.")

    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise TaskGenerationError(
                f"Output directory {output_dir} already exists and is non-empty. "
                "Pass --overwrite to replace it."
            )
        shutil.rmtree(output_dir)

    gen_start = time.perf_counter()
    source_manifest, scene_records = _load_scene_records(
        scenes_dir, difficulty_filter=difficulty
    )
    allowed_set = set(families) if families else None

    primary_solver = NetworkXSolver()
    secondary_solver = NativePythonSolver()

    seen_fingerprints: set[str] = set()
    valid_candidates: list[BenchmarkTaskRecord] = []
    rejected_records: list[RejectedTaskRecord] = []
    rejection_reasons: dict[str, int] = {}
    semantic_duplicate_count = 0
    solver_disagreement_count = 0
    total_candidates = 0
    ineligible_candidates = 0

    for s_rec in scene_records:
        svg_text = s_rec.svg_path.read_text(encoding="utf-8")
        png_bytes = s_rec.png_path.read_bytes()
        try:
            svg_root = ET.fromstring(svg_text)
            svg_ids: set[str] = {
                elem.attrib["data-component-id"]
                for elem in svg_root.iter()
                if "data-component-id" in elem.attrib
            }
        except ET.ParseError:
            svg_ids = set()

        png_ok = False
        try:
            with Image.open(io.BytesIO(png_bytes)) as im_v:
                im_v.verify()
            with Image.open(io.BytesIO(png_bytes)) as im:
                rgb = im.convert("RGB")
                png_ok = im.size[0] > 0 and im.size[1] > 0 and sum(ImageStat.Stat(rgb).stddev) > 1.0
        except Exception:
            png_ok = False

        specs, scene_ineligible = count_and_generate_specs_for_scene(
            s_rec.scene, allowed_families=allowed_set
        )
        ineligible_candidates += scene_ineligible
        rel_img_path = f"images/{s_rec.folder_name}.png"

        for spec in specs:
            total_candidates += 1
            fp = compute_semantic_fingerprint(s_rec.scene_id, spec)
            task_id = compute_opaque_task_id(fp)

            if fp in seen_fingerprints:
                semantic_duplicate_count += 1
                reason = "semantic_duplicate"
                rejection_reasons[reason] = rejection_reasons.get(reason, 0) + 1
                rejected_records.append(
                    RejectedTaskRecord(
                        task_id=task_id,
                        scene_id=s_rec.scene_id,
                        question_family=spec.question_family,
                        question_spec=spec,
                        rejection_reasons=[reason],
                    )
                )
                continue
            seen_fingerprints.add(fp)

            p_res = primary_solver.solve(s_rec.scene, spec)
            s_res = secondary_solver.solve(s_rec.scene, spec)

            if p_res.success and s_res.success:
                agree = compare_answers(
                    spec.answer_type, p_res.answer, s_res.answer
                ) and compare_answers(spec.answer_type, s_res.answer, p_res.answer)
                if not agree:
                    solver_disagreement_count += 1
                    reason = "solver_disagreement"
                    rejection_reasons[reason] = rejection_reasons.get(reason, 0) + 1
                    rejected_records.append(
                        RejectedTaskRecord(
                            task_id=task_id,
                            scene_id=s_rec.scene_id,
                            question_family=spec.question_family,
                            question_spec=spec,
                            rejection_reasons=[reason],
                            primary_answer=p_res.answer,
                            secondary_answer=s_res.answer,
                        )
                    )
                    continue
            else:
                reason = "solver_failure"
                rejection_reasons[reason] = rejection_reasons.get(reason, 0) + 1
                rejected_records.append(
                    RejectedTaskRecord(
                        task_id=task_id,
                        scene_id=s_rec.scene_id,
                        question_family=spec.question_family,
                        question_spec=spec,
                        rejection_reasons=[
                            p_res.error or s_res.error or "solver_failure"
                        ],
                        primary_answer=p_res.answer,
                        secondary_answer=s_res.answer,
                    )
                )
                continue

            question_text = render_question_text(spec)
            choices = (
                [str(c) for c in spec.parameters.get("allowed_choices", [])]
                if spec.answer_type == AnswerType.CATEGORICAL
                else None
            )
            format_instr = build_response_format_instructions(spec.answer_type, choices=choices)
            complexity = compute_task_complexity(s_rec.scene, spec, p_res.answer)  # type: ignore[arg-type]

            task_record = BenchmarkTaskRecord(
                task_id=task_id,
                scene_id=s_rec.scene_id,
                seed=s_rec.scene.seed,
                question_family=spec.question_family,
                question_spec=spec,
                question=question_text,
                image_path=rel_img_path,
                answer_type=spec.answer_type,
                reference_answer=p_res.answer,  # type: ignore[arg-type]
                scene_difficulty=s_rec.difficulty,
                topology_family=s_rec.topology_family,
                theme=s_rec.theme,
                complexity=complexity,
                semantic_fingerprint=fp,
                primary_solver_result=p_res,
                secondary_solver_result=s_res,
                validation_status=ValidationStatus.VALID,
                response_format_instructions=format_instr,
                generation_metadata={
                    "source_scene_folder": s_rec.folder_name,
                    "master_seed": master_seed,
                },
            )

            task_errors = validate_task_bundle(
                task_record,
                s_rec.scene,
                svg_component_ids=svg_ids,
                png_bytes=(None if png_ok else png_bytes),
                png_verified=png_ok,
                recompute_solvers=False,  # already solved above
            )
            if task_errors:
                for err in task_errors:
                    key = err.split(":")[0]
                    rejection_reasons[key] = rejection_reasons.get(key, 0) + 1
                rejected_records.append(
                    RejectedTaskRecord(
                        task_id=task_id,
                        scene_id=s_rec.scene_id,
                        question_family=spec.question_family,
                        question_spec=spec,
                        rejection_reasons=task_errors,
                        primary_answer=p_res.answer,
                        secondary_answer=s_res.answer,
                    )
                )
                continue

            valid_candidates.append(task_record)

    selected = _select_balanced_tasks(valid_candidates, count, master_seed, salt)
    gen_duration = round(time.perf_counter() - gen_start, 3)

    # Export portable dataset package (one image & scene JSON per unique referenced scene)
    output_dir.mkdir(parents=True, exist_ok=True)
    images_dir = output_dir / "images"
    scenes_out_dir = output_dir / "scenes"
    images_dir.mkdir(parents=True, exist_ok=True)
    scenes_out_dir.mkdir(parents=True, exist_ok=True)

    rec_by_scene_id = {r.scene_id: r for r in scene_records}
    referenced_scene_ids = sorted({t.scene_id for t in selected})
    scene_map: dict[str, dict[str, str]] = {}
    for sid in referenced_scene_ids:
        s_rec = rec_by_scene_id[sid]
        dst_img = images_dir / f"{s_rec.folder_name}.png"
        dst_scene_dir = scenes_out_dir / s_rec.folder_name
        dst_scene_dir.mkdir(parents=True, exist_ok=True)
        dst_scene_json = dst_scene_dir / "scene.json"
        dst_svg = dst_scene_dir / "diagram.svg"

        shutil.copy2(s_rec.png_path, dst_img)
        shutil.copy2(s_rec.scene_json_path, dst_scene_json)
        shutil.copy2(s_rec.svg_path, dst_svg)

        scene_map[sid] = {
            "scene_json": f"scenes/{s_rec.folder_name}/scene.json",
            "diagram_svg": f"scenes/{s_rec.folder_name}/diagram.svg",
            "image_png": f"images/{s_rec.folder_name}.png",
        }

    tasks_path = output_dir / "tasks.jsonl"
    model_tasks_path = output_dir / "model_tasks.jsonl"
    rejected_path = output_dir / "rejected_tasks.jsonl"

    tasks_path.write_text(
        "\n".join(t.model_dump_json() for t in selected) + ("\n" if selected else ""),
        encoding="utf-8",
    )
    model_tasks_path.write_text(
        "\n".join(t.to_model_facing().model_dump_json() for t in selected)
        + ("\n" if selected else ""),
        encoding="utf-8",
    )
    rejected_path.write_text(
        "\n".join(r.model_dump_json() for r in rejected_records)
        + ("\n" if rejected_records else ""),
        encoding="utf-8",
    )

    dataset_id_payload = json.dumps(
        {
            "master_seed": master_seed,
            "source_scenes_dataset_id": source_manifest.dataset_id,
            "task_ids": [t.task_id for t in selected],
        },
        sort_keys=True,
    ).encode("utf-8")
    dataset_id = f"bmk_{hashlib.sha256(dataset_id_payload).hexdigest()[:12]}"

    manifest = TaskDatasetManifest(
        dataset_id=dataset_id,
        source_scenes_dataset_id=source_manifest.dataset_id,
        master_seed=master_seed,
        generation_config={
            "count": count,
            "difficulty_filter": difficulty,
            "families": [f.value for f in families] if families else "all",
            "source_scenes_dir": str(scenes_dir.as_posix()),
        },
        relative_paths={
            "tasks_jsonl": "tasks.jsonl",
            "model_tasks_jsonl": "model_tasks.jsonl",
            "rejected_tasks_jsonl": "rejected_tasks.jsonl",
            "generation_report_json": "generation_report.json",
            "validation_report_json": "validation_report.json",
        },
        checksums={
            "tasks_jsonl_sha256": _sha256_file(tasks_path),
            "model_tasks_jsonl_sha256": _sha256_file(model_tasks_path),
        },
        scene_map=scene_map,
    )
    (output_dir / "manifest.json").write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

    # Compute distributions and write generation_report.json
    fam_dist: dict[str, int] = {}
    diff_dist: dict[str, int] = {}
    topo_dist: dict[str, int] = {}
    ans_summary: dict[str, dict[str, int]] = {}
    for t in selected:
        fk = t.question_family.value
        dk = str(t.scene_difficulty)
        fam_dist[fk] = fam_dist.get(fk, 0) + 1
        diff_dist[dk] = diff_dist.get(dk, 0) + 1
        topo_dist[t.topology_family] = topo_dist.get(t.topology_family, 0) + 1

        bucket = ans_summary.setdefault(fk, {})
        if isinstance(t.reference_answer, bool):
            ak = "true" if t.reference_answer else "false"
        elif isinstance(t.reference_answer, list):
            ak = "empty_list" if len(t.reference_answer) == 0 else "non_empty_list"
        else:
            ak = str(t.reference_answer)
        bucket[ak] = bucket.get(ak, 0) + 1

    # Independently validate the exported dataset package end-to-end
    val_report = validate_task_dataset(output_dir)
    (output_dir / "validation_report.json").write_text(
        val_report.model_dump_json(indent=2), encoding="utf-8"
    )

    pre_rej_solved = len(valid_candidates) + solver_disagreement_count
    agree_rate = (
        round(len(valid_candidates) / pre_rej_solved, 4) if pre_rej_solved > 0 else 1.0
    )
    attempted_validation = max(0, total_candidates - semantic_duplicate_count)
    validation_failures = max(0, len(rejected_records) - semantic_duplicate_count)
    unselected_eligible = max(0, len(valid_candidates) - len(selected))

    accounting = CandidateAccounting(
        enumerated_candidates=total_candidates,
        ineligible_candidates=ineligible_candidates,
        duplicate_candidates=semantic_duplicate_count,
        attempted_validation=attempted_validation,
        validation_failures=validation_failures,
        eligible_unselected_candidates=unselected_eligible,
        accepted_tasks=len(selected),
        pre_selection_solver_agreed=len(valid_candidates),
        pre_selection_solver_total=pre_rej_solved,
        exported_solver_agreed=val_report.valid_tasks - val_report.solver_disagreement_count
        if val_report.passed
        else max(0, val_report.total_tasks - val_report.solver_disagreement_count),
        exported_solver_total=val_report.total_tasks,
    )

    gen_report = TaskGenerationReport(
        dataset_id=dataset_id,
        master_seed=master_seed,
        requested_count=count,
        total_candidates=total_candidates,
        accepted_count=len(selected),
        rejected_count=len(rejected_records),
        semantic_duplicate_count=semantic_duplicate_count,
        solver_disagreement_count=solver_disagreement_count,
        solver_agreement_rate_pre_rejection=agree_rate,
        unique_scenes=len(referenced_scene_ids),
        generation_duration_seconds=gen_duration,
        validation_duration_seconds=val_report.validation_duration_seconds,
        question_family_distribution=dict(sorted(fam_dist.items())),
        difficulty_distribution=dict(sorted(diff_dist.items())),
        topology_distribution=dict(sorted(topo_dist.items())),
        answer_distribution_summary={
            k: dict(sorted(v.items())) for k, v in sorted(ans_summary.items())
        },
        rejection_reasons=dict(sorted(rejection_reasons.items())),
        candidate_accounting=accounting,
    )
    (output_dir / "generation_report.json").write_text(
        gen_report.model_dump_json(indent=2), encoding="utf-8"
    )

    if not val_report.passed:
        raise TaskGenerationError(
            f"Exported dataset failed independent validation: {val_report.failure_reasons}"
        )

    return manifest, gen_report, val_report
