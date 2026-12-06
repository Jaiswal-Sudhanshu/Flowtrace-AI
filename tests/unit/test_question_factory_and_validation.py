"""Unit and mutation tests for question specs, answer normalization, and task validation."""

from __future__ import annotations

from tests.fixtures.scene_fixtures import (
    make_bypass_route,
    make_diamond_equal_shortest_paths,
    make_open_linear_chain,
)

from flowtrace.generator.layout import layout_and_route_scene
from flowtrace.reasoning.primary_solver import NetworkXSolver
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.renderer.raster import rasterize_svg_to_png
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    GraphMode,
    QuestionFamily,
    QuestionSpec,
    TaskComplexityMetadata,
)
from flowtrace.schemas.scene import ComponentState, Connection, Point2D, SceneGraph
from flowtrace.schemas.task import (
    UNREACHABLE_SENTINEL,
    AnswerType,
    ValidationStatus,
    compare_answers,
)
from flowtrace.tasks.templates import (
    build_response_format_instructions,
    compute_opaque_task_id,
    compute_semantic_fingerprint,
    render_question_text,
)
from flowtrace.validation.task_validator import validate_task_bundle


def _render_fixture(scene: SceneGraph) -> tuple[SceneGraph, str, bytes]:
    hints = {c.component_id: (i, 0) for i, c in enumerate(scene.components)}
    laid_out = layout_and_route_scene(scene, hints, set())
    svg = render_scene_svg(laid_out)
    png, _, _ = rasterize_svg_to_png(svg)
    return laid_out, svg, png


def test_answer_normalization_and_strict_type_comparison() -> None:
    assert compare_answers(AnswerType.CATEGORICAL, " OPEN ", "open") is True
    assert compare_answers(AnswerType.CATEGORICAL, "closed", "open") is False

    assert compare_answers(AnswerType.HOP_COUNT, 4, 4) is True
    assert compare_answers(AnswerType.HOP_COUNT, "4", 4) is False
    assert compare_answers(AnswerType.HOP_COUNT, True, 1) is False
    assert compare_answers(AnswerType.HOP_COUNT, "unreachable", UNREACHABLE_SENTINEL) is True
    assert compare_answers(AnswerType.HOP_COUNT, "there are 4 hops", 4) is False

    assert compare_answers(AnswerType.COMPONENT_SET, ["T03", "T02"], ["T02", "T03"]) is True
    assert compare_answers(AnswerType.COMPONENT_PATH, ["T01", "T02"], ["T01", "T02"]) is True
    assert compare_answers(AnswerType.COMPONENT_PATH, ["T02", "T01"], ["T01", "T02"]) is False


def test_semantic_duplicate_detection_ignores_wording_template() -> None:
    spec_a = QuestionSpec(
        question_family=QuestionFamily.COMPONENT_COUNTING,
        graph_mode=GraphMode.SCENE,
        answer_type=AnswerType.INTEGER,
        parameters={"component_type": "valve", "state": None},
        template_id="count_total_v1",
    )
    spec_b = spec_a.model_copy(update={"template_id": "count_total_v2"})

    q_a = render_question_text(spec_a)
    q_b = render_question_text(spec_b)
    assert q_a != q_b
    assert compute_semantic_fingerprint("scene_1", spec_a) == compute_semantic_fingerprint(
        "scene_1", spec_b
    )


def test_task_validation_rejects_invalid_component_ambiguous_path_and_wrong_answer() -> None:
    scene, svg, png = _render_fixture(make_open_linear_chain())
    valid_spec = QuestionSpec(
        question_family=QuestionFamily.MULTI_HOP_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.HOP_COUNT,
        source_id="T01",
        target_id="T02",
        relevant_component_ids=["T01", "T02"],
        template_id="min_hops_v1",
    )
    p_res = NetworkXSolver().solve(scene, valid_spec)
    s_res = NativePythonSolver().solve(scene, valid_spec)
    fp = compute_semantic_fingerprint(scene.scene_id, valid_spec)
    task = BenchmarkTaskRecord(
        task_id=compute_opaque_task_id(fp),
        scene_id=scene.scene_id,
        seed=scene.seed,
        question_family=QuestionFamily.MULTI_HOP_PATH,
        question_spec=valid_spec,
        question=render_question_text(valid_spec),
        image_path="images/fix_open_linear.png",
        answer_type=AnswerType.HOP_COUNT,
        reference_answer=p_res.answer,  # type: ignore[arg-type]
        scene_difficulty=1,
        topology_family="linear",
        theme="engineering",
        complexity=TaskComplexityMetadata(
            reasoning_depth=3,
            min_relevant_path_length=3,
            branch_count=0,
            relevant_state_dependent_components=2,
            alternative_path_count=1,
            relevant_component_count=2,
            distractor_component_count=2,
            has_directed_cycle=False,
        ),
        semantic_fingerprint=fp,
        primary_solver_result=p_res,
        secondary_solver_result=s_res,
        validation_status=ValidationStatus.VALID,
        response_format_instructions=build_response_format_instructions(AnswerType.HOP_COUNT),
    )
    assert validate_task_bundle(task, scene, svg_text=svg, png_bytes=png) == []

    # 1. Wrong stored reference answer rejected
    wrong_task = task.model_copy(update={"reference_answer": 99})
    errs_wrong = validate_task_bundle(wrong_task, scene, svg_text=svg, png_bytes=png)
    assert any(e.startswith("reference_answer_mismatch") for e in errs_wrong)

    # 2. Invalid component reference rejected
    bad_spec = valid_spec.model_copy(
        update={"target_id": "T99", "relevant_component_ids": ["T01", "T99"]}
    )
    bad_ref_task = task.model_copy(update={"question_spec": bad_spec})
    errs_ref = validate_task_bundle(bad_ref_task, scene, svg_text=svg, png_bytes=png)
    assert any(e.startswith("invalid_component_reference") for e in errs_ref)

    # 3. Ambiguous unique shortest path on diamond rejected
    diamond = make_diamond_equal_shortest_paths()
    ambig_spec = QuestionSpec(
        question_family=QuestionFamily.UNIQUE_SHORTEST_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.COMPONENT_PATH,
        source_id="T01",
        target_id="T02",
        relevant_component_ids=["T01", "T02"],
        template_id="unique_path_v1",
    )
    ambig_fp = compute_semantic_fingerprint(diamond.scene_id, ambig_spec)
    ambig_task = task.model_copy(
        update={
            "task_id": compute_opaque_task_id(ambig_fp),
            "scene_id": diamond.scene_id,
            "question_family": QuestionFamily.UNIQUE_SHORTEST_PATH,
            "question_spec": ambig_spec,
            "answer_type": AnswerType.COMPONENT_PATH,
            "reference_answer": ["T01", "J01", "V01", "J02", "T02"],
            "semantic_fingerprint": ambig_fp,
        }
    )
    errs_ambig = validate_task_bundle(ambig_task, diamond)
    assert any(e.startswith("ambiguous_shortest_path") for e in errs_ambig)


def test_graph_mutations_change_expected_answers_and_fail_stale_reference() -> None:
    base_scene = make_open_linear_chain()
    hop_spec = QuestionSpec(
        question_family=QuestionFamily.MULTI_HOP_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.HOP_COUNT,
        source_id="T01",
        target_id="T02",
        relevant_component_ids=["T01", "T02"],
        template_id="min_hops_v1",
    )
    p_orig = NetworkXSolver().solve(base_scene, hop_spec)
    s_orig = NativePythonSolver().solve(base_scene, hop_spec)
    assert p_orig.answer == 3 and s_orig.answer == 3

    fp = compute_semantic_fingerprint(base_scene.scene_id, hop_spec)
    stale_task = BenchmarkTaskRecord(
        task_id=compute_opaque_task_id(fp),
        scene_id=base_scene.scene_id,
        seed=base_scene.seed,
        question_family=QuestionFamily.MULTI_HOP_PATH,
        question_spec=hop_spec,
        question=render_question_text(hop_spec),
        image_path="images/fix.png",
        answer_type=AnswerType.HOP_COUNT,
        reference_answer=3,
        scene_difficulty=1,
        topology_family="linear",
        theme="engineering",
        complexity=TaskComplexityMetadata(
            reasoning_depth=3,
            min_relevant_path_length=3,
            branch_count=0,
            relevant_state_dependent_components=2,
            alternative_path_count=1,
            relevant_component_count=2,
            distractor_component_count=2,
            has_directed_cycle=False,
        ),
        semantic_fingerprint=fp,
        primary_solver_result=p_orig,
        secondary_solver_result=s_orig,
        validation_status=ValidationStatus.VALID,
        response_format_instructions=build_response_format_instructions(AnswerType.HOP_COUNT),
    )

    # Mutation A: Valve state open -> closed
    mut_valve = base_scene.model_copy(
        update={
            "components": [
                c.model_copy(update={"state": ComponentState.CLOSED})
                if c.component_id == "V01"
                else c
                for c in base_scene.components
            ]
        }
    )
    assert any(
        e.startswith("reference_answer_mismatch")
        for e in validate_task_bundle(stale_task, mut_valve)
    )

    # Mutation B: Pump state on -> off
    mut_pump = base_scene.model_copy(
        update={
            "components": [
                c.model_copy(update={"state": ComponentState.OFF})
                if c.component_id == "P01"
                else c
                for c in base_scene.components
            ]
        }
    )
    assert any(
        e.startswith("reference_answer_mismatch")
        for e in validate_task_bundle(stale_task, mut_pump)
    )

    # Mutation C: Reverse edge direction E03 (V01 -> T02 becomes T02 -> V01)
    mut_rev = base_scene.model_copy(
        update={
            "connections": [
                Connection(
                    connection_id=e.connection_id,
                    source_id="T02",
                    target_id="V01",
                    geometry=[Point2D(x=0, y=0), Point2D(x=10, y=0)],
                )
                if e.connection_id == "E03"
                else e
                for e in base_scene.connections
            ]
        }
    )
    assert any(
        e.startswith("reference_answer_mismatch")
        for e in validate_task_bundle(stale_task, mut_rev)
    )

    # Mutation D: Break connectivity (drop E02)
    mut_drop = base_scene.model_copy(
        update={"connections": [e for e in base_scene.connections if e.connection_id != "E02"]}
    )
    assert any(
        e.startswith("reference_answer_mismatch")
        for e in validate_task_bundle(stale_task, mut_drop)
    )


def test_model_facing_projection_contains_no_reference_answer() -> None:
    scene = make_bypass_route(bypass_open=True)
    spec = QuestionSpec(
        question_family=QuestionFamily.ALTERNATIVE_ROUTING,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.BOOLEAN,
        source_id="T01",
        target_id="T02",
        relevant_component_ids=["T01", "T02"],
        parameters={"min_routes": 2},
        template_id="alt_route_v1",
    )
    p_res = NetworkXSolver().solve(scene, spec)
    s_res = NativePythonSolver().solve(scene, spec)
    fp = compute_semantic_fingerprint(scene.scene_id, spec)
    rec = BenchmarkTaskRecord(
        task_id=compute_opaque_task_id(fp),
        scene_id=scene.scene_id,
        seed=scene.seed,
        question_family=QuestionFamily.ALTERNATIVE_ROUTING,
        question_spec=spec,
        question=render_question_text(spec),
        image_path="images/bypass.png",
        answer_type=AnswerType.BOOLEAN,
        reference_answer=True,
        scene_difficulty=2,
        topology_family="bypass",
        theme="engineering",
        complexity=TaskComplexityMetadata(
            reasoning_depth=4,
            min_relevant_path_length=4,
            branch_count=1,
            relevant_state_dependent_components=3,
            alternative_path_count=2,
            relevant_component_count=4,
            distractor_component_count=3,
            has_directed_cycle=False,
        ),
        semantic_fingerprint=fp,
        primary_solver_result=p_res,
        secondary_solver_result=s_res,
        validation_status=ValidationStatus.VALID,
        response_format_instructions=build_response_format_instructions(AnswerType.BOOLEAN),
    )
    mt = rec.to_model_facing().model_dump()
    assert "reference_answer" not in mt
    assert "scene_id" not in mt
    assert "question_spec" not in mt
    assert "primary_solver_result" not in mt
