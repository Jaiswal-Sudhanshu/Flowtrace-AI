"""Unit tests for counterfactual twin validation and evaluation metrics."""

from __future__ import annotations

from tests.fixtures.scene_fixtures import make_bypass_route, make_open_linear_chain

from flowtrace.counterfactual.operators import (
    apply_appearance_intervention,
    apply_valve_state_intervention,
)
from flowtrace.counterfactual.visual_diff import compute_visual_diff
from flowtrace.evaluation.metrics import (
    ModelPredictionRecord,
    compute_pair_evaluation_metrics,
)
from flowtrace.generator.layout import layout_and_route_scene
from flowtrace.reasoning.primary_solver import NetworkXSolver
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.renderer.raster import rasterize_svg_to_png
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.schemas.counterfactual import (
    AnswerRelationship,
    CounterfactualPairRecord,
    InterventionOperator,
    PairCategory,
)
from flowtrace.schemas.generation import VisualTheme
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    GraphMode,
    QuestionFamily,
    QuestionSpec,
)
from flowtrace.schemas.task import AnswerType, ValidationStatus
from flowtrace.tasks.complexity import compute_task_complexity
from flowtrace.tasks.templates import (
    build_response_format_instructions,
    compute_opaque_task_id,
    compute_semantic_fingerprint,
    render_question_text,
)
from flowtrace.validation.twin_validator import validate_twin_pair


def _build_pair(category: PairCategory):
    if category == PairCategory.APPEARANCE_ONLY:
        base_sc = make_open_linear_chain()
        hints = {c.component_id: (i, 0) for i, c in enumerate(base_sc.components)}
        orig_sc = layout_and_route_scene(base_sc, hints, set())
        app_res = apply_appearance_intervention(orig_sc, InterventionOperator.THEME_MONOCHROME)
        twin_sc = app_res.twin_scene
        op = InterventionOperator.THEME_MONOCHROME
        tid = None
        ov, mv = app_res.original_value, app_res.modified_value
        orig_svg = render_scene_svg(orig_sc, theme=VisualTheme.ENGINEERING)
        twin_svg = render_scene_svg(twin_sc, theme=app_res.theme, style=app_res.style_options)
        spec = QuestionSpec(
            question_family=QuestionFamily.MULTI_HOP_PATH,
            graph_mode=GraphMode.OPERATIONAL,
            answer_type=AnswerType.HOP_COUNT,
            source_id="T01",
            target_id="T02",
            relevant_component_ids=["T01", "T02"],
            template_id="min_hops_v1",
        )
        rel = AnswerRelationship.PRESERVED
    elif category == PairCategory.ANSWER_CHANGING_SEMANTIC:
        base_sc = make_open_linear_chain()
        hints = {c.component_id: (i, 0) for i, c in enumerate(base_sc.components)}
        orig_sc = layout_and_route_scene(base_sc, hints, set())
        v_res = apply_valve_state_intervention(orig_sc, "V01")
        twin_sc = v_res.twin_scene
        op = InterventionOperator.VALVE_STATE
        tid = "V01"
        ov, mv = v_res.original_value, v_res.modified_value
        orig_svg = render_scene_svg(orig_sc)
        twin_svg = render_scene_svg(twin_sc)
        spec = QuestionSpec(
            question_family=QuestionFamily.OPERATIONAL_REACHABILITY,
            graph_mode=GraphMode.OPERATIONAL,
            answer_type=AnswerType.COMPONENT_SET,
            source_id="T01",
            relevant_component_ids=["T01"],
            template_id="op_reach_v1",
        )
        rel = AnswerRelationship.CHANGED
    else:
        # ANSWER_PRESERVING_SEMANTIC: bypass is open, close V02 on bypass -> T02 still reachable!
        base_sc = make_bypass_route(bypass_open=True)
        hints = {c.component_id: (i, 0) for i, c in enumerate(base_sc.components)}
        orig_sc = layout_and_route_scene(base_sc, hints, set())
        v_res = apply_valve_state_intervention(orig_sc, "V02")
        twin_sc = v_res.twin_scene
        op = InterventionOperator.VALVE_STATE
        tid = "V02"
        ov, mv = v_res.original_value, v_res.modified_value
        orig_svg = render_scene_svg(orig_sc)
        twin_svg = render_scene_svg(twin_sc)
        spec = QuestionSpec(
            question_family=QuestionFamily.OPERATIONAL_REACHABILITY,
            graph_mode=GraphMode.OPERATIONAL,
            answer_type=AnswerType.COMPONENT_SET,
            source_id="T01",
            relevant_component_ids=["T01"],
            template_id="op_reach_v1",
        )
        rel = AnswerRelationship.PRESERVED

    orig_png, _, _ = rasterize_svg_to_png(orig_svg)
    twin_png, _, _ = rasterize_svg_to_png(twin_svg)
    p_orig = NetworkXSolver().solve(orig_sc, spec)
    s_orig = NativePythonSolver().solve(orig_sc, spec)
    p_twin = NetworkXSolver().solve(twin_sc, spec)
    s_twin = NativePythonSolver().solve(twin_sc, spec)

    fp_orig = compute_semantic_fingerprint(orig_sc.scene_id, spec)
    fp_twin = compute_semantic_fingerprint(twin_sc.scene_id, spec)
    q_txt = render_question_text(spec)
    fmt = build_response_format_instructions(spec.answer_type)

    orig_t = BenchmarkTaskRecord(
        task_id=compute_opaque_task_id(fp_orig),
        scene_id=orig_sc.scene_id,
        seed=1,
        question_family=spec.question_family,
        question_spec=spec,
        question=q_txt,
        image_path="images/img_orig00000000.png",
        answer_type=spec.answer_type,
        reference_answer=p_orig.answer,  # type: ignore[arg-type]
        scene_difficulty=1,
        topology_family="linear",
        theme="engineering",
        complexity=compute_task_complexity(orig_sc, spec, p_orig.answer),  # type: ignore[arg-type]
        semantic_fingerprint=fp_orig,
        primary_solver_result=p_orig,
        secondary_solver_result=s_orig,
        validation_status=ValidationStatus.VALID,
        response_format_instructions=fmt,
    )
    twin_t = orig_t.model_copy(
        update={
            "task_id": compute_opaque_task_id(
                fp_twin + (op.value if category == PairCategory.APPEARANCE_ONLY else "")
            ),
            "scene_id": twin_sc.scene_id,
            "reference_answer": p_twin.answer,
            "image_path": "images/img_twin00000000.png",
            "semantic_fingerprint": fp_twin,
            "primary_solver_result": p_twin,
            "secondary_solver_result": s_twin,
        }
    )
    vdiff, _ = compute_visual_diff(
        orig_sc,
        orig_png,
        twin_png,
        pair_category=category,
        operator=op,
        target_id=tid,
    )
    pair = CounterfactualPairRecord(
        pair_id="ftp_0123456789abcd",
        original_task_id=orig_t.task_id,
        twin_task_id=twin_t.task_id,
        original_scene_id=orig_sc.scene_id,
        twin_scene_id=twin_sc.scene_id,
        question_family=spec.question_family,
        question_spec=spec,
        question=q_txt,
        answer_type=spec.answer_type,
        scene_difficulty=1,
        topology_family="linear",
        pair_category=category,
        intervention_operator=op,
        target_id=tid,
        original_value=ov,
        modified_value=mv,
        expected_answer_relationship=rel,
        verified_answer_relationship=rel,
        original_reference_answer=p_orig.answer,  # type: ignore[arg-type]
        twin_reference_answer=p_twin.answer,  # type: ignore[arg-type]
        original_image_path="images/img_orig00000000.png",
        twin_image_path="images/img_twin00000000.png",
        layout_invariance_verified=True,
        semantic_difference_count=(0 if category == PairCategory.APPEARANCE_ONLY else 1),
        visual_diff=vdiff,
        primary_solver_original=p_orig,
        secondary_solver_original=s_orig,
        primary_solver_twin=p_twin,
        secondary_solver_twin=s_twin,
        generation_seed=42,
        validation_status=ValidationStatus.VALID,
    )
    return pair, orig_sc, twin_sc, orig_t, twin_t, orig_svg, twin_svg, orig_png, twin_png


def test_all_three_pair_categories_validate_cleanly() -> None:
    for cat in PairCategory:
        pair, os, ts, ot, tt, osv, tsv, op, tp = _build_pair(cat)
        errs = validate_twin_pair(
            pair,
            os,
            ts,
            ot,
            tt,
            orig_svg=osv,
            twin_svg=tsv,
            orig_png=op,
            twin_png=tp,
        )
        assert errs == [], f"{cat.value} failed: {errs}"


def test_twin_validation_rejects_invalid_relationship_and_unchanged_image() -> None:
    pair, os, ts, ot, tt, osv, tsv, op, tp = _build_pair(PairCategory.ANSWER_CHANGING_SEMANTIC)

    wrong_rel = pair.model_copy(
        update={
            "pair_category": PairCategory.ANSWER_PRESERVING_SEMANTIC,
            "expected_answer_relationship": AnswerRelationship.PRESERVED,
        }
    )
    errs_rel = validate_twin_pair(
        wrong_rel, os, ts, ot, tt, orig_svg=osv, twin_svg=tsv, orig_png=op, twin_png=tp
    )
    assert any("answer_relationship_mismatch" in e for e in errs_rel)

    errs_same = validate_twin_pair(
        pair, os, ts, ot, tt, orig_svg=osv, twin_svg=tsv, orig_png=op, twin_png=op
    )
    assert any("unchanged_image" in e for e in errs_same)


def test_pair_evaluation_metrics_with_synthetic_predictions() -> None:
    p_a, *_ = _build_pair(PairCategory.ANSWER_CHANGING_SEMANTIC)
    p_b, *_ = _build_pair(PairCategory.ANSWER_PRESERVING_SEMANTIC)
    p_c, *_ = _build_pair(PairCategory.APPEARANCE_ONLY)

    # Adjust task IDs so all 3 pairs have unique tasks
    p_a = p_a.model_copy(
        update={"pair_id": "ftp_a", "original_task_id": "orig_a", "twin_task_id": "twin_a"}
    )
    p_b = p_b.model_copy(
        update={"pair_id": "ftp_b", "original_task_id": "orig_b", "twin_task_id": "twin_b"}
    )
    p_c = p_c.model_copy(
        update={"pair_id": "ftp_c", "original_task_id": "orig_c", "twin_task_id": "twin_c"}
    )

    preds = {
        # Category A: orig right (["T02"]), twin fails to update (still ["T02"], wrong!)
        "orig_a": ModelPredictionRecord(task_id="orig_a", predicted_answer=["T02"]),
        "twin_a": ModelPredictionRecord(task_id="twin_a", predicted_answer=["T02"]),
        # Category B: orig wrong ([]), twin consistently wrong ([]) -> consistency 1.0!
        "orig_b": ModelPredictionRecord(task_id="orig_b", predicted_answer=[]),
        "twin_b": ModelPredictionRecord(task_id="twin_b", predicted_answer=[]),
        # Category C: orig right (3), twin right (3)
        "orig_c": ModelPredictionRecord(task_id="orig_c", predicted_answer=3),
        "twin_c": ModelPredictionRecord(task_id="twin_c", predicted_answer=3),
    }

    metrics = compute_pair_evaluation_metrics([p_a, p_b, p_c], preds)
    assert metrics.total_pairs == 3
    assert metrics.missing_response_count == 0
    assert metrics.baseline_accuracy.numerator == 2
    assert metrics.baseline_accuracy.denominator == 3
    assert metrics.semantic_twin_accuracy.numerator == 0
    assert metrics.semantic_twin_accuracy.denominator == 2
    assert metrics.joint_pair_accuracy.numerator == 1
    assert metrics.joint_pair_accuracy.denominator == 3
    assert metrics.conditional_counterfactual_accuracy.value == 0.0
    assert metrics.appearance_robustness.value == 1.0
    assert metrics.answer_preserving_consistency.value == 1.0
    assert metrics.semantic_answer_change_rate.value == 0.0
    assert metrics.semantic_correct_change_rate.value == 0.0

    # Empty input handles zero denominators explicitly
    empty_metrics = compute_pair_evaluation_metrics([], {})
    assert empty_metrics.baseline_accuracy.denominator == 0
    assert empty_metrics.baseline_accuracy.value is None
