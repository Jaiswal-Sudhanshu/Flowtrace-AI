"""Mutation Validation Laboratory for evaluating FlowTrace benchmark validators."""

from __future__ import annotations

import copy
import io
import time
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pydantic import ValidationError

from flowtrace.counterfactual.operators import (
    apply_valve_state_intervention,
)
from flowtrace.reasoning.primary_solver import NetworkXSolver
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.schemas.counterfactual import (
    AnswerRelationship,
    CounterfactualPairRecord,
    PairCategory,
    TwinDatasetManifest,
)
from flowtrace.schemas.mutation import (
    MutationCaseResult,
    MutationCategory,
    MutationOutcome,
    MutationReport,
)
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    GraphMode,
    QuestionFamily,
    QuestionSpec,
    SolverResult,
)
from flowtrace.schemas.scene import (
    Component,
    ComponentState,
    ComponentType,
    Connection,
    Point2D,
    SceneGraph,
)
from flowtrace.schemas.task import UNREACHABLE_SENTINEL, AnswerType
from flowtrace.validation.scene_validator import validate_scene_bundle
from flowtrace.validation.task_validator import validate_task_bundle
from flowtrace.validation.twin_validator import validate_twin_pair


def _blank_png_bytes(width: int = 400, height: int = 200) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _fixture_linear_open() -> SceneGraph:
    return SceneGraph(
        scene_id="mut_fix_linear",
        seed=1,
        components=[
            Component(
                component_id="T01",
                component_type=ComponentType.SOURCE_TANK,
                state=ComponentState.ACTIVE,
                position=Point2D(x=50, y=100),
                label="T01",
            ),
            Component(
                component_id="P01",
                component_type=ComponentType.PUMP,
                state=ComponentState.ON,
                position=Point2D(x=150, y=100),
                label="P01",
            ),
            Component(
                component_id="V01",
                component_type=ComponentType.VALVE,
                state=ComponentState.OPEN,
                position=Point2D(x=250, y=100),
                label="V01",
            ),
            Component(
                component_id="T02",
                component_type=ComponentType.DESTINATION_TANK,
                state=ComponentState.ACTIVE,
                position=Point2D(x=350, y=100),
                label="T02",
            ),
        ],
        connections=[
            Connection(connection_id="E01", source_id="T01", target_id="P01"),
            Connection(connection_id="E02", source_id="P01", target_id="V01"),
            Connection(connection_id="E03", source_id="V01", target_id="T02"),
        ],
    )


def _run_case(
    mutation_id: str,
    category: MutationCategory,
    operator_name: str,
    artifact_id: str,
    expected_outcome: str,
    fn: Callable[[], tuple[bool, str, str]],
) -> MutationCaseResult:
    """Execute a single mutation or control check and classify outcome."""
    t0 = time.perf_counter()
    try:
        rejected, detector, reason = fn()
        dur = round((time.perf_counter() - t0) * 1000.0, 3)
        actual = "rejected" if rejected else "accepted"

        if expected_outcome == "rejected":
            classification = MutationOutcome.KILLED if rejected else MutationOutcome.SURVIVED
        elif expected_outcome == "accepted":
            classification = MutationOutcome.KILLED if not rejected else MutationOutcome.SURVIVED
        elif expected_outcome == "equivalent":
            classification = MutationOutcome.EQUIVALENT
        else:
            classification = MutationOutcome.EXECUTION_ERROR

        return MutationCaseResult(
            mutation_id=mutation_id,
            category=category,
            operator_name=operator_name,
            artifact_id=artifact_id,
            expected_outcome=expected_outcome,
            actual_outcome=actual,
            classification=classification,
            detecting_validator=detector,
            failure_reason=reason,
            duration_ms=dur,
        )
    except Exception as exc:
        dur = round((time.perf_counter() - t0) * 1000.0, 3)
        return MutationCaseResult(
            mutation_id=mutation_id,
            category=category,
            operator_name=operator_name,
            artifact_id=artifact_id,
            expected_outcome=expected_outcome,
            actual_outcome="error",
            classification=MutationOutcome.EXECUTION_ERROR,
            detecting_validator="exception",
            failure_reason=str(exc),
            duration_ms=dur,
        )


def run_mutation_laboratory(
    twin_dataset_dir: Path,
    *,
    output_path: Path | None = None,
) -> MutationReport:
    """Execute comprehensive mutation and control experiments over a Phase 04 twin dataset."""
    t_start = time.perf_counter()
    manifest_path = twin_dataset_dir / "manifest.json"
    pairs_path = twin_dataset_dir / "pairs.jsonl"
    tasks_path = twin_dataset_dir / "tasks.jsonl"

    if not manifest_path.is_file() or not pairs_path.is_file() or not tasks_path.is_file():
        raise FileNotFoundError(f"Incomplete twin dataset under {twin_dataset_dir}.")

    manifest = TwinDatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    pairs = [
        CounterfactualPairRecord.model_validate_json(ln)
        for ln in pairs_path.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    tasks_by_id = {
        rec.task_id: rec
        for rec in (
            BenchmarkTaskRecord.model_validate_json(ln)
            for ln in tasks_path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        )
    }
    if not pairs:
        raise ValueError("Twin dataset contains zero pairs.")

    scene_cache: dict[str, tuple[SceneGraph, str]] = {}
    img_cache: dict[str, bytes] = {}

    def _get_scene(sid: str) -> tuple[SceneGraph, str]:
        if sid not in scene_cache:
            e = manifest.scene_map[sid]
            s = SceneGraph.from_json(
                (twin_dataset_dir / e["scene_json"]).read_text(encoding="utf-8")
            )
            svg = (twin_dataset_dir / e["diagram_svg"]).read_text(encoding="utf-8")
            scene_cache[sid] = (s, svg)
        return scene_cache[sid]

    def _get_img(rel: str) -> bytes:
        if rel not in img_cache:
            img_cache[rel] = (twin_dataset_dir / rel).read_bytes()
        return img_cache[rel]

    # Pick diverse representative pairs & tasks
    sem_pairs = [p for p in pairs if p.pair_category == PairCategory.ANSWER_CHANGING_SEMANTIC]
    pres_pairs = [p for p in pairs if p.pair_category == PairCategory.ANSWER_PRESERVING_SEMANTIC]
    app_pairs = [p for p in pairs if p.pair_category == PairCategory.APPEARANCE_ONLY]

    def _by_atype(atype: AnswerType) -> list[BenchmarkTaskRecord]:
        return [t for t in tasks_by_id.values() if t.answer_type == atype]

    cases: list[MutationCaseResult] = []
    idx_counter = 0

    def _next_id(prefix: str) -> str:
        nonlocal idx_counter
        idx_counter += 1
        return f"mut_{prefix}_{idx_counter:03d}"

    # 1. GROUND TRUTH MUTATIONS (12 diverse faults)
    bool_tasks = _by_atype(AnswerType.BOOLEAN)[:2]
    int_tasks = _by_atype(AnswerType.INTEGER)[:2]
    cat_tasks = _by_atype(AnswerType.CATEGORICAL)[:2]
    hop_int_tasks = [
        t for t in _by_atype(AnswerType.HOP_COUNT) if isinstance(t.reference_answer, int)
    ][:2]
    hop_unreach_tasks = [
        t for t in _by_atype(AnswerType.HOP_COUNT) if t.reference_answer == UNREACHABLE_SENTINEL
    ][:1]
    set_nonempty = [
        t
        for t in _by_atype(AnswerType.COMPONENT_SET)
        if isinstance(t.reference_answer, list) and len(t.reference_answer) >= 1
    ][:2]
    path_tasks = [
        t
        for t in _by_atype(AnswerType.COMPONENT_PATH)
        if isinstance(t.reference_answer, list) and len(t.reference_answer) >= 3
    ][:2]

    def _check_task_mut(
        t_mut: BenchmarkTaskRecord,
        sc: SceneGraph,
        svg: str | None,
        png: bytes,
    ) -> tuple[bool, str, str]:
        errs = validate_task_bundle(t_mut, sc, svg_text=svg, png_bytes=png, png_verified=True)
        return (len(errs) > 0, "validate_task_bundle", "; ".join(errs))

    for t in bool_tasks:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        t_mut = t.model_copy(update={"reference_answer": not bool(t.reference_answer)})
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "flip_boolean_answer",
                t.task_id,
                "rejected",
                lambda tm=t_mut, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )

    for t in int_tasks:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        t_mut = t.model_copy(update={"reference_answer": int(t.reference_answer) + 1})  # type: ignore[arg-type]
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "alter_integer_answer",
                t.task_id,
                "rejected",
                lambda tm=t_mut, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )

    for t in cat_tasks:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        bad_cat = "fault" if t.reference_answer != "fault" else "open"
        t_mut = t.model_copy(update={"reference_answer": bad_cat})
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "wrong_categorical_state",
                t.task_id,
                "rejected",
                lambda tm=t_mut, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )

    for t in hop_int_tasks:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        t_mut = t.model_copy(update={"reference_answer": int(t.reference_answer) + 2})  # type: ignore[arg-type]
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "alter_hop_count",
                t.task_id,
                "rejected",
                lambda tm=t_mut, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )

    for t in hop_unreach_tasks:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        t_mut = t.model_copy(update={"reference_answer": 3})
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "unreachable_replaced_with_int",
                t.task_id,
                "rejected",
                lambda tm=t_mut, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )

    for t in set_nonempty:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        orig_set = list(t.reference_answer)  # type: ignore[arg-type]
        t_rem = t.model_copy(update={"reference_answer": orig_set[1:]})
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "remove_required_set_member",
                t.task_id,
                "rejected",
                lambda tm=t_rem, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )
        t_add = t.model_copy(update={"reference_answer": sorted([*orig_set, "Z99"])})
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "add_spurious_set_member",
                t.task_id,
                "rejected",
                lambda tm=t_add, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )

    for t in path_tasks:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        t_rev = t.model_copy(update={"reference_answer": list(reversed(list(t.reference_answer)))})  # type: ignore[arg-type]
        cases.append(
            _run_case(
                _next_id("gt"),
                MutationCategory.GROUND_TRUTH,
                "reverse_ordered_path",
                t.task_id,
                "rejected",
                lambda tm=t_rev, s=sc, sv=svg, p=png: _check_task_mut(tm, s, sv, p),
            )
        )

    # 2. GRAPH MUTATIONS (12 faults)
    sample_scenes = [_get_scene(p.original_scene_id)[0] for p in sem_pairs[:3]]
    for sc in sample_scenes:

        def _dup_id(s: SceneGraph = sc) -> tuple[bool, str, str]:
            try:
                raw = s.model_dump()
                raw["components"].append(copy.deepcopy(raw["components"][0]))
                SceneGraph.model_validate(raw)
                return False, "SceneGraph", "accepted duplicate id"
            except ValidationError as exc:
                return True, "SceneGraph", str(exc).splitlines()[0]

        def _bad_endpoint(s: SceneGraph = sc) -> tuple[bool, str, str]:
            try:
                raw = s.model_dump()
                raw["connections"][0]["target_id"] = "NONEXISTENT_99"
                SceneGraph.model_validate(raw)
                return False, "SceneGraph", "accepted invalid endpoint"
            except ValidationError as exc:
                return True, "SceneGraph", str(exc).splitlines()[0]

        def _bad_state(s: SceneGraph = sc) -> tuple[bool, str, str]:
            try:
                raw = s.model_dump()
                for c in raw["components"]:
                    if c["component_type"] == ComponentType.PUMP.value:
                        c["state"] = ComponentState.OPEN.value
                        break
                SceneGraph.model_validate(raw)
                return False, "SceneGraph", "accepted invalid pump state"
            except ValidationError as exc:
                return True, "SceneGraph", str(exc).splitlines()[0]

        cases.append(
            _run_case(
                _next_id("graph"),
                MutationCategory.GRAPH,
                "duplicate_component_id",
                sc.scene_id,
                "rejected",
                _dup_id,
            )
        )
        cases.append(
            _run_case(
                _next_id("graph"),
                MutationCategory.GRAPH,
                "invalid_connection_endpoint",
                sc.scene_id,
                "rejected",
                _bad_endpoint,
            )
        )
        cases.append(
            _run_case(
                _next_id("graph"),
                MutationCategory.GRAPH,
                "invalid_component_state",
                sc.scene_id,
                "rejected",
                _bad_state,
            )
        )

    # Stale reference answer under relevant graph mutations (valve/pump/edge reversal/edge removal)
    for p in sem_pairs[:4]:
        orig_sc, orig_svg = _get_scene(p.original_scene_id)
        twin_sc, _ = _get_scene(p.twin_scene_id)
        orig_task = tasks_by_id[p.original_task_id]
        orig_png = _get_img(p.original_image_path)
        cases.append(
            _run_case(
                _next_id("graph"),
                MutationCategory.GRAPH,
                f"stale_answer_after_{p.intervention_operator.value}",
                p.original_task_id,
                "rejected",
                lambda ot=orig_task, ts=twin_sc, sv=orig_svg, pn=orig_png: (
                    len(
                        errs := validate_task_bundle(
                            ot.model_copy(update={"scene_id": ts.scene_id}),
                            ts,
                            png_bytes=pn,
                            png_verified=True,
                        )
                    )
                    > 0,
                    "validate_task_bundle",
                    "; ".join(errs),
                ),
            )
        )

    # Reverse relevant edge / remove relevant edge on open linear fixture with stale answer
    lin_sc = _fixture_linear_open()
    lin_spec = QuestionSpec(
        question_family=QuestionFamily.MULTI_HOP_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.HOP_COUNT,
        source_id="T01",
        target_id="T02",
        relevant_component_ids=["T01", "T02"],
        template_id="min_hops_v1",
    )
    p_lin = NetworkXSolver().solve(lin_sc, lin_spec)
    s_lin = NativePythonSolver().solve(lin_sc, lin_spec)
    from flowtrace.tasks.complexity import compute_task_complexity
    from flowtrace.tasks.templates import (
        build_response_format_instructions,
        compute_opaque_task_id,
        compute_semantic_fingerprint,
        render_question_text,
    )

    lin_fp = compute_semantic_fingerprint(lin_sc.scene_id, lin_spec)
    lin_task = BenchmarkTaskRecord(
        task_id=compute_opaque_task_id(lin_fp),
        scene_id=lin_sc.scene_id,
        seed=1,
        question_family=QuestionFamily.MULTI_HOP_PATH,
        question_spec=lin_spec,
        question=render_question_text(lin_spec),
        image_path="images/img_000000000000.png",
        answer_type=AnswerType.HOP_COUNT,
        reference_answer=3,
        scene_difficulty=1,
        topology_family="linear",
        theme="engineering",
        complexity=compute_task_complexity(lin_sc, lin_spec, 3),
        semantic_fingerprint=lin_fp,
        primary_solver_result=p_lin,
        secondary_solver_result=s_lin,
        response_format_instructions=build_response_format_instructions(AnswerType.HOP_COUNT),
    )

    lin_rev = lin_sc.model_copy(
        update={
            "connections": [
                c.model_copy(update={"source_id": c.target_id, "target_id": c.source_id})
                if c.connection_id == "E03"
                else c
                for c in lin_sc.connections
            ]
        }
    )
    lin_drop = lin_sc.model_copy(
        update={"connections": [c for c in lin_sc.connections if c.connection_id != "E02"]}
    )
    cases.append(
        _run_case(
            _next_id("graph"),
            MutationCategory.GRAPH,
            "reverse_edge_stale_answer",
            lin_task.task_id,
            "rejected",
            lambda: (
                len(e := validate_task_bundle(lin_task, lin_rev)) > 0,
                "validate_task_bundle",
                "; ".join(e),
            ),
        )
    )
    cases.append(
        _run_case(
            _next_id("graph"),
            MutationCategory.GRAPH,
            "remove_edge_stale_answer",
            lin_task.task_id,
            "rejected",
            lambda: (
                len(e := validate_task_bundle(lin_task, lin_drop)) > 0,
                "validate_task_bundle",
                "; ".join(e),
            ),
        )
    )

    # 3. RENDERING MUTATIONS (12 faults)
    for p in sem_pairs[:2]:
        sc, svg = _get_scene(p.original_scene_id)
        png = _get_img(p.original_image_path)
        comp0 = sc.components[0]

        # Remove component label text
        svg_no_label = svg.replace(f">{comp0.component_id}", ">")
        cases.append(
            _run_case(
                _next_id("render"),
                MutationCategory.RENDERING,
                "remove_component_label",
                sc.scene_id,
                "rejected",
                lambda s=sc, sv=svg_no_label, pn=png: (
                    not (r := validate_scene_bundle(s, sv, pn)).passed,
                    "validate_scene_bundle",
                    "; ".join(r.errors),
                ),
            )
        )

        # Remove directional arrow marker
        svg_no_arrow = svg.replace('id="ft-arrow"', 'id="ft-removed"')
        cases.append(
            _run_case(
                _next_id("render"),
                MutationCategory.RENDERING,
                "remove_directional_arrow",
                sc.scene_id,
                "rejected",
                lambda s=sc, sv=svg_no_arrow, pn=png: (
                    not (r := validate_scene_bundle(s, sv, pn)).passed,
                    "validate_scene_bundle",
                    "; ".join(r.errors),
                ),
            )
        )

        # Render open valve as closed (or state mismatch in SVG)
        valve = next((c for c in sc.components if c.component_type == ComponentType.VALVE), None)
        if valve is not None:
            wrong_st = "closed" if valve.state == ComponentState.OPEN else "open"
            svg_wrong_state = svg.replace(
                f'data-component-id="{valve.component_id}" data-component-type="valve" '
                f'data-state="{valve.state.value}"',
                f'data-component-id="{valve.component_id}" data-component-type="valve" '
                f'data-state="{wrong_st}"',
            )
            cases.append(
                _run_case(
                    _next_id("render"),
                    MutationCategory.RENDERING,
                    "render_valve_wrong_state",
                    sc.scene_id,
                    "rejected",
                    lambda s=sc, sv=svg_wrong_state, pn=png: (
                        not (r := validate_scene_bundle(s, sv, pn)).passed,
                        "validate_scene_bundle",
                        "; ".join(r.errors),
                    ),
                )
            )

        # Remove connection from SVG
        conn0 = sc.connections[0].connection_id
        svg_no_conn = svg.replace(f'data-connection-id="{conn0}"', 'data-removed-conn="1"')
        cases.append(
            _run_case(
                _next_id("render"),
                MutationCategory.RENDERING,
                "remove_rendered_connection",
                sc.scene_id,
                "rejected",
                lambda s=sc, sv=svg_no_conn, pn=png: (
                    not (r := validate_scene_bundle(s, sv, pn)).passed,
                    "validate_scene_bundle",
                    "; ".join(r.errors),
                ),
            )
        )

        # Blank / mismatched PNG image
        blank_png = _blank_png_bytes()
        cases.append(
            _run_case(
                _next_id("render"),
                MutationCategory.RENDERING,
                "scene_to_blank_image_mismatch",
                sc.scene_id,
                "rejected",
                lambda s=sc, sv=svg, pn=blank_png: (
                    not (r := validate_scene_bundle(s, sv, pn)).passed,
                    "validate_scene_bundle",
                    "; ".join(r.errors),
                ),
            )
        )

        # Overlapping components
        ov_comps = list(sc.components)
        ov_comps[1] = ov_comps[1].model_copy(update={"position": ov_comps[0].position})
        ov_sc = sc.model_copy(update={"components": ov_comps})
        cases.append(
            _run_case(
                _next_id("render"),
                MutationCategory.RENDERING,
                "overlapping_component_coords",
                sc.scene_id,
                "rejected",
                lambda s=ov_sc, sv=svg, pn=png: (
                    not (r := validate_scene_bundle(s, sv, pn)).passed,
                    "validate_scene_bundle",
                    "; ".join(r.errors),
                ),
            )
        )

    def _check_pair(
        pr: CounterfactualPairRecord,
        os: SceneGraph,
        ts: SceneGraph,
        ot: BenchmarkTaskRecord,
        tt: BenchmarkTaskRecord,
        osv: str,
        tsv: str,
        op: bytes,
        tp: bytes,
    ) -> tuple[bool, str, str]:
        errs = validate_twin_pair(
            pr, os, ts, ot, tt, orig_svg=osv, twin_svg=tsv, orig_png=op, twin_png=tp
        )
        return (len(errs) > 0, "validate_twin_pair", "; ".join(errs))

    # 4. TWIN INTEGRITY MUTATIONS (12 faults)
    for p in sem_pairs[:2]:
        orig_sc, orig_svg = _get_scene(p.original_scene_id)
        twin_sc, twin_svg = _get_scene(p.twin_scene_id)
        orig_t = tasks_by_id[p.original_task_id]
        twin_t = tasks_by_id[p.twin_task_id]
        orig_png = _get_img(p.original_image_path)
        twin_png = _get_img(p.twin_image_path)

        # Two semantic edits instead of one
        extra_comp = next(
            (
                c
                for c in twin_sc.components
                if c.component_id != p.target_id
                and c.component_type == ComponentType.VALVE
                and c.state in (ComponentState.OPEN, ComponentState.CLOSED)
            ),
            None,
        )
        if extra_comp is not None:
            double_sc = apply_valve_state_intervention(twin_sc, extra_comp.component_id).twin_scene
            cases.append(
                _run_case(
                    _next_id("twin"),
                    MutationCategory.TWIN_INTEGRITY,
                    "double_semantic_change",
                    p.pair_id,
                    "rejected",
                    lambda pr=p, os=orig_sc, ts=double_sc, ot=orig_t, tt=twin_t, osv=orig_svg,
                    tsv=twin_svg, op=orig_png, tp=twin_png: _check_pair(
                        pr, os, ts, ot, tt, osv, tsv, op, tp
                    ),
                )
            )

        # Move unrelated component position
        moved_comps = list(twin_sc.components)
        moved_comps[0] = moved_comps[0].model_copy(
            update={
                "position": Point2D(x=moved_comps[0].position.x + 12.0, y=moved_comps[0].position.y)
            }
        )
        moved_sc = twin_sc.model_copy(update={"components": moved_comps})
        cases.append(
            _run_case(
                _next_id("twin"),
                MutationCategory.TWIN_INTEGRITY,
                "unrelated_position_shift",
                p.pair_id,
                "rejected",
                lambda pr=p, os=orig_sc, ts=moved_sc, ot=orig_t, tt=twin_t, osv=orig_svg,
                tsv=twin_svg, op=orig_png, tp=twin_png: _check_pair(
                    pr, os, ts, ot, tt, osv, tsv, op, tp
                ),
            )
        )

        # Unexpected question wording change
        drifted_tt = twin_t.model_copy(update={"question": twin_t.question + " (altered)"})
        cases.append(
            _run_case(
                _next_id("twin"),
                MutationCategory.TWIN_INTEGRITY,
                "question_wording_drift",
                p.pair_id,
                "rejected",
                lambda pr=p, os=orig_sc, ts=twin_sc, ot=orig_t, tt=drifted_tt, osv=orig_svg,
                tsv=twin_svg, op=orig_png, tp=twin_png: _check_pair(
                    pr, os, ts, ot, tt, osv, tsv, op, tp
                ),
            )
        )

        # Incorrect expected_answer_relationship
        wrong_rel_pair = p.model_copy(
            update={
                "pair_category": PairCategory.ANSWER_PRESERVING_SEMANTIC,
                "expected_answer_relationship": AnswerRelationship.PRESERVED,
            }
        )
        cases.append(
            _run_case(
                _next_id("twin"),
                MutationCategory.TWIN_INTEGRITY,
                "wrong_expected_relationship",
                p.pair_id,
                "rejected",
                lambda pr=wrong_rel_pair, os=orig_sc, ts=twin_sc, ot=orig_t, tt=twin_t,
                osv=orig_svg, tsv=twin_svg, op=orig_png, tp=twin_png: _check_pair(
                    pr, os, ts, ot, tt, osv, tsv, op, tp
                ),
            )
        )

        # Replace modified image with original image
        cases.append(
            _run_case(
                _next_id("twin"),
                MutationCategory.TWIN_INTEGRITY,
                "replace_twin_image_with_orig",
                p.pair_id,
                "rejected",
                lambda pr=p, os=orig_sc, ts=twin_sc, ot=orig_t, tt=twin_t, osv=orig_svg,
                tsv=twin_svg, op=orig_png: _check_pair(pr, os, ts, ot, tt, osv, tsv, op, op),
            )
        )

    for p in app_pairs[:2]:
        orig_sc, orig_svg = _get_scene(p.original_scene_id)
        twin_sc, twin_svg = _get_scene(p.twin_scene_id)
        orig_t = tasks_by_id[p.original_task_id]
        twin_t = tasks_by_id[p.twin_task_id]
        orig_png = _get_img(p.original_image_path)
        twin_png = _get_img(p.twin_image_path)
        v_target = next(
            (
                c
                for c in twin_sc.components
                if c.component_type == ComponentType.VALVE
                and c.state in (ComponentState.OPEN, ComponentState.CLOSED)
            ),
            None,
        )
        if v_target is not None:
            sem_in_app = apply_valve_state_intervention(twin_sc, v_target.component_id).twin_scene
            cases.append(
                _run_case(
                    _next_id("twin"),
                    MutationCategory.TWIN_INTEGRITY,
                    "semantic_edit_in_appearance_twin",
                    p.pair_id,
                    "rejected",
                    lambda pr=p, os=orig_sc, ts=sem_in_app, ot=orig_t, tt=twin_t, osv=orig_svg,
                    tsv=twin_svg, op=orig_png, tp=twin_png: _check_pair(
                        pr, os, ts, ot, tt, osv, tsv, op, tp
                    ),
                )
            )

    # 5. SOLVER MUTATIONS (6 faults using temporary patched faulty solver behavior)
    from tests.fixtures.scene_fixtures import (
        make_closed_valve_chain,
        make_inactive_pump_chain,
        make_reverse_direction_scene,
    )

    def _run_solver_mutation(
        mut_name: str,
        sc: SceneGraph,
        spec: QuestionSpec,
        expected_ref: object,
        faulty_fn: Callable[[object, SceneGraph, QuestionSpec], SolverResult],
    ) -> MutationCaseResult:
        def _exec() -> tuple[bool, str, str]:
            fp = compute_semantic_fingerprint(sc.scene_id, spec)
            p_res = NetworkXSolver().solve(sc, spec)
            s_res = NativePythonSolver().solve(sc, spec)
            rec = BenchmarkTaskRecord(
                task_id=compute_opaque_task_id(fp),
                scene_id=sc.scene_id,
                seed=sc.seed,
                question_family=spec.question_family,
                question_spec=spec,
                question=render_question_text(spec),
                image_path="images/img_000000000000.png",
                answer_type=spec.answer_type,
                reference_answer=expected_ref,  # type: ignore[arg-type]
                scene_difficulty=1,
                topology_family="linear",
                theme="engineering",
                complexity=compute_task_complexity(sc, spec, expected_ref),  # type: ignore[arg-type]
                semantic_fingerprint=fp,
                primary_solver_result=p_res,
                secondary_solver_result=s_res,
                response_format_instructions=build_response_format_instructions(spec.answer_type),
            )
            with patch.object(NativePythonSolver, "solve", faulty_fn):
                errs = validate_task_bundle(rec, sc, recompute_solvers=True)
            return (len(errs) > 0, "dual_solver_agreement", "; ".join(errs))

        return _run_case(
            _next_id("solver"), MutationCategory.SOLVER, mut_name, sc.scene_id, "rejected", _exec
        )

    op_reach_spec = QuestionSpec(
        question_family=QuestionFamily.OPERATIONAL_REACHABILITY,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.COMPONENT_SET,
        source_id="T01",
        relevant_component_ids=["T01"],
        template_id="op_reach_v1",
    )
    phys_reach_spec = QuestionSpec(
        question_family=QuestionFamily.PHYSICAL_REACHABILITY,
        graph_mode=GraphMode.PHYSICAL,
        answer_type=AnswerType.COMPONENT_SET,
        source_id="T01",
        relevant_component_ids=["T01"],
        template_id="phys_reach_v1",
    )
    hop_fix_spec = QuestionSpec(
        question_family=QuestionFamily.MULTI_HOP_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.HOP_COUNT,
        source_id="T01",
        target_id="T02",
        relevant_component_ids=["T01", "T02"],
        template_id="min_hops_v1",
    )

    # Fault 1: Treat closed valves as traversable
    closed_sc = make_closed_valve_chain()
    cases.append(
        _run_solver_mutation(
            "faulty_solver_closed_valve_traversable",
            closed_sc,
            op_reach_spec,
            [],
            lambda _self, _sc, _sp: SolverResult(
                solver_name="faulty", success=True, answer=["T02"]
            ),
        )
    )
    # Fault 2: Treat inactive pump as active
    off_pump_sc = make_inactive_pump_chain()
    cases.append(
        _run_solver_mutation(
            "faulty_solver_off_pump_active",
            off_pump_sc,
            op_reach_spec,
            [],
            lambda _self, _sc, _sp: SolverResult(
                solver_name="faulty", success=True, answer=["T02"]
            ),
        )
    )
    # Fault 3: Ignore pipeline direction
    rev_sc = make_reverse_direction_scene()
    cases.append(
        _run_solver_mutation(
            "faulty_solver_ignore_edge_direction",
            rev_sc,
            phys_reach_spec,
            [],
            lambda _self, _sc, _sp: SolverResult(
                solver_name="faulty", success=True, answer=["T02"]
            ),
        )
    )
    # Fault 4: Off-by-one hop count
    cases.append(
        _run_solver_mutation(
            "faulty_solver_hop_off_by_one",
            lin_sc,
            hop_fix_spec,
            3,
            lambda _self, _sc, _sp: SolverResult(solver_name="faulty", success=True, answer=4),
        )
    )
    # Fault 5: Return UNREACHABLE on open chain
    cases.append(
        _run_solver_mutation(
            "faulty_solver_false_unreachable",
            lin_sc,
            hop_fix_spec,
            3,
            lambda _self, _sc, _sp: SolverResult(
                solver_name="faulty", success=True, answer=UNREACHABLE_SENTINEL
            ),
        )
    )

    # 6. EQUIVALENT / NON-APPLICABLE MUTATIONS (4 cases)
    # Flipping a valve state has no effect on PHYSICAL_REACHABILITY or DIRECT_CONNECTIVITY
    phys_tasks = _by_atype(AnswerType.COMPONENT_SET)
    phys_only = [
        t for t in phys_tasks if t.question_family == QuestionFamily.PHYSICAL_REACHABILITY
    ][:2]
    for t in phys_only:
        sc, svg = _get_scene(t.scene_id)
        png = _get_img(t.image_path)
        v_t = next(
            (
                c
                for c in sc.components
                if c.component_type == ComponentType.VALVE
                and c.state in (ComponentState.OPEN, ComponentState.CLOSED)
            ),
            None,
        )
        if v_t is not None:
            sc_eq = apply_valve_state_intervention(sc, v_t.component_id).twin_scene
            cases.append(
                _run_case(
                    _next_id("eq"),
                    MutationCategory.GRAPH,
                    "valve_toggle_on_physical_query",
                    t.task_id,
                    "equivalent",
                    lambda tm=t.model_copy(update={"scene_id": sc_eq.scene_id}), s=sc_eq, pn=png: (
                        _check_task_mut(tm, s, None, pn)
                    ),
                )
            )

    # 7. VALID UNMODIFIED CONTROLS & LEGITIMATE APPEARANCE TWINS (10 controls -> false rejections)
    control_pairs = [*sem_pairs[:4], *pres_pairs[:3], *app_pairs[:3]]
    for p in control_pairs:
        orig_sc, orig_svg = _get_scene(p.original_scene_id)
        twin_sc, twin_svg = _get_scene(p.twin_scene_id)
        orig_t = tasks_by_id[p.original_task_id]
        twin_t = tasks_by_id[p.twin_task_id]
        orig_png = _get_img(p.original_image_path)
        twin_png = _get_img(p.twin_image_path)
        cases.append(
            _run_case(
                _next_id("ctrl"),
                MutationCategory.CONTROL,
                f"valid_control_{p.pair_category.value}",
                p.pair_id,
                "accepted",
                lambda pr=p, os=orig_sc, ts=twin_sc, ot=orig_t, tt=twin_t, osv=orig_svg,
                tsv=twin_svg, op=orig_png, tp=twin_png: _check_pair(
                    pr, os, ts, ot, tt, osv, tsv, op, tp
                ),
            )
        )

    # Aggregate statistics (separating faults from valid controls and equivalent mutations)
    fault_cases = [
        c
        for c in cases
        if c.category != MutationCategory.CONTROL and c.classification != MutationOutcome.EQUIVALENT
    ]
    killed = sum(1 for c in fault_cases if c.classification == MutationOutcome.KILLED)
    survived = sum(1 for c in fault_cases if c.classification == MutationOutcome.SURVIVED)
    exec_errs = sum(1 for c in fault_cases if c.classification == MutationOutcome.EXECUTION_ERROR)
    equiv = sum(1 for c in cases if c.classification == MutationOutcome.EQUIVALENT)
    applicable = killed + survived

    control_cases = [c for c in cases if c.category == MutationCategory.CONTROL]
    false_rej = sum(1 for c in control_cases if c.classification != MutationOutcome.KILLED)
    ctrl_rate = round(false_rej / len(control_cases), 4) if control_cases else 0.0
    score = round(killed / applicable, 4) if applicable > 0 else 0.0

    cat_breakdown: dict[str, dict[str, int]] = {}
    for c in cases:
        b = cat_breakdown.setdefault(c.category.value, {})
        b[c.classification.value] = b.get(c.classification.value, 0) + 1

    report = MutationReport(
        dataset_id=manifest.dataset_id,
        total_experiments=len(cases),
        applicable_mutations=applicable,
        killed=killed,
        survived=survived,
        equivalent=equiv,
        execution_errors=exec_errs,
        mutation_score=score,
        control_count=len(control_cases),
        control_false_rejections=false_rej,
        control_false_rejection_rate=ctrl_rate,
        duration_seconds=round(time.perf_counter() - t_start, 3),
        category_breakdown=cat_breakdown,
        surviving_mutation_ids=[
            c.mutation_id for c in fault_cases if c.classification == MutationOutcome.SURVIVED
        ],
        cases=cases,
    )

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")

    return report
