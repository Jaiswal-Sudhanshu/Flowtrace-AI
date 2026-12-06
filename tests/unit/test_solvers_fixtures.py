"""Independent unit tests for NetworkX primary solver and native Python secondary solver."""

from __future__ import annotations

import ast
from pathlib import Path

from tests.fixtures.scene_fixtures import (
    make_bypass_route,
    make_closed_valve_chain,
    make_diamond_equal_shortest_paths,
    make_directed_cycle_scene,
    make_disconnected_scene,
    make_inactive_pump_chain,
    make_multi_source_multi_dest,
    make_open_linear_chain,
    make_parallel_branches,
    make_reverse_direction_scene,
)

from flowtrace.generator.pipeline import generate_validated_scene
from flowtrace.reasoning.primary_solver import NetworkXSolver
from flowtrace.reasoning.secondary_solver import NativePythonSolver
from flowtrace.schemas.generation import TopologyFamily
from flowtrace.schemas.question import GraphMode, QuestionFamily, QuestionSpec
from flowtrace.schemas.scene import ComponentState, ComponentType
from flowtrace.schemas.task import UNREACHABLE_SENTINEL, AnswerType, compare_answers
from flowtrace.tasks.factory import generate_eligible_specs_for_scene


def _solve_both(scene, spec):
    p_res = NetworkXSolver().solve(scene, spec)
    s_res = NativePythonSolver().solve(scene, spec)
    assert p_res.success is True, p_res.error
    assert s_res.success is True, s_res.error
    assert compare_answers(spec.answer_type, p_res.answer, s_res.answer)
    assert compare_answers(spec.answer_type, s_res.answer, p_res.answer)
    return p_res.answer


def test_secondary_solver_never_imports_networkx_or_primary_solver() -> None:
    src_path = Path("src/flowtrace/reasoning/secondary_solver.py")
    tree = ast.parse(src_path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)

    assert not any("networkx" in mod or "primary_solver" in mod for mod in imported)


def test_linear_open_closed_valve_and_inactive_pump_fixtures() -> None:
    open_scene = make_open_linear_chain()
    closed_scene = make_closed_valve_chain()
    off_pump_scene = make_inactive_pump_chain()

    op_reach_spec = QuestionSpec(
        question_family=QuestionFamily.OPERATIONAL_REACHABILITY,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.COMPONENT_SET,
        source_id="T01",
        template_id="op_reach_v1",
    )
    phys_reach_spec = QuestionSpec(
        question_family=QuestionFamily.PHYSICAL_REACHABILITY,
        graph_mode=GraphMode.PHYSICAL,
        answer_type=AnswerType.COMPONENT_SET,
        source_id="T01",
        template_id="phys_reach_v1",
    )
    hop_spec = QuestionSpec(
        question_family=QuestionFamily.MULTI_HOP_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.HOP_COUNT,
        source_id="T01",
        target_id="T02",
        template_id="min_hops_v1",
    )
    crit_valve_spec = QuestionSpec(
        question_family=QuestionFamily.CRITICAL_COMPONENT,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.COMPONENT_SET,
        source_id="T01",
        target_id="T02",
        parameters={"candidate_type": ComponentType.VALVE.value},
        template_id="crit_valve_v1",
    )
    uniq_path_spec = QuestionSpec(
        question_family=QuestionFamily.UNIQUE_SHORTEST_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.COMPONENT_PATH,
        source_id="T01",
        target_id="T02",
        template_id="unique_path_v1",
    )

    assert _solve_both(open_scene, op_reach_spec) == ["T02"]
    assert _solve_both(open_scene, hop_spec) == 3
    assert _solve_both(open_scene, crit_valve_spec) == ["V01"]
    assert _solve_both(open_scene, uniq_path_spec) == ["T01", "P01", "V01", "T02"]

    assert _solve_both(closed_scene, phys_reach_spec) == ["T02"]
    assert _solve_both(closed_scene, op_reach_spec) == []
    assert _solve_both(closed_scene, hop_spec) == UNREACHABLE_SENTINEL

    assert _solve_both(off_pump_scene, phys_reach_spec) == ["T02"]
    assert _solve_both(off_pump_scene, op_reach_spec) == []
    assert _solve_both(off_pump_scene, hop_spec) == UNREACHABLE_SENTINEL


def test_parallel_bypass_and_multi_source_fixtures() -> None:
    par = make_parallel_branches()
    assert _solve_both(
        par,
        QuestionSpec(
            question_family=QuestionFamily.OPERATIONAL_REACHABILITY,
            graph_mode=GraphMode.OPERATIONAL,
            answer_type=AnswerType.COMPONENT_SET,
            source_id="T01",
            template_id="op_reach_v1",
        ),
    ) == ["T02"]
    assert _solve_both(
        par,
        QuestionSpec(
            question_family=QuestionFamily.DIRECT_CONNECTIVITY,
            graph_mode=GraphMode.PHYSICAL,
            answer_type=AnswerType.COMPONENT_SET,
            source_id="J01",
            parameters={"direction": "downstream"},
            template_id="direct_down_v1",
        ),
    ) == ["V01", "V02"]

    bypass_open = make_bypass_route(bypass_open=True)
    bypass_closed = make_bypass_route(bypass_open=False)

    alt_spec = QuestionSpec(
        question_family=QuestionFamily.ALTERNATIVE_ROUTING,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.BOOLEAN,
        source_id="T01",
        target_id="T02",
        parameters={"min_routes": 2},
        template_id="alt_route_v1",
    )
    crit_spec = QuestionSpec(
        question_family=QuestionFamily.CRITICAL_COMPONENT,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.COMPONENT_SET,
        source_id="T01",
        target_id="T02",
        parameters={"candidate_type": ComponentType.VALVE.value},
        template_id="crit_valve_v1",
    )
    hop_spec = QuestionSpec(
        question_family=QuestionFamily.MULTI_HOP_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.HOP_COUNT,
        source_id="T01",
        target_id="T02",
        template_id="min_hops_v1",
    )
    assert _solve_both(bypass_open, alt_spec) is True
    assert _solve_both(bypass_open, crit_spec) == []
    assert _solve_both(bypass_open, hop_spec) == 4  # T01->J01->V02->J02->T02

    assert _solve_both(bypass_closed, alt_spec) is False
    assert _solve_both(bypass_closed, crit_spec) == ["V01"]
    assert _solve_both(bypass_closed, hop_spec) == 5  # T01->J01->P01->V01->J02->T02

    multi = make_multi_source_multi_dest()
    assert _solve_both(
        multi,
        QuestionSpec(
            question_family=QuestionFamily.UPSTREAM_DEPENDENCY,
            graph_mode=GraphMode.OPERATIONAL,
            answer_type=AnswerType.COMPONENT_SET,
            target_id="T03",
            template_id="upstream_src_v1",
        ),
    ) == ["T01"]
    assert _solve_both(
        multi,
        QuestionSpec(
            question_family=QuestionFamily.UPSTREAM_DEPENDENCY,
            graph_mode=GraphMode.OPERATIONAL,
            answer_type=AnswerType.COMPONENT_SET,
            target_id="T04",
            template_id="upstream_src_v1",
        ),
    ) == []


def test_disconnected_cycle_reverse_and_ambiguous_diamond_fixtures() -> None:
    disc = make_disconnected_scene()
    assert _solve_both(
        disc,
        QuestionSpec(
            question_family=QuestionFamily.PHYSICAL_REACHABILITY,
            graph_mode=GraphMode.PHYSICAL,
            answer_type=AnswerType.COMPONENT_SET,
            source_id="T01",
            template_id="phys_reach_v1",
        ),
    ) == ["T02"]

    cyc_open = make_directed_cycle_scene(return_open=True)
    cyc_blocked = make_directed_cycle_scene(return_open=False)
    cyc_op_spec = QuestionSpec(
        question_family=QuestionFamily.DIRECTED_CYCLE_DETECTION,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.BOOLEAN,
        template_id="cycle_op_v1",
    )
    cyc_phys_spec = QuestionSpec(
        question_family=QuestionFamily.DIRECTED_CYCLE_DETECTION,
        graph_mode=GraphMode.PHYSICAL,
        answer_type=AnswerType.BOOLEAN,
        template_id="cycle_phys_v1",
    )
    assert _solve_both(cyc_open, cyc_op_spec) is True
    assert _solve_both(cyc_blocked, cyc_op_spec) is False
    assert _solve_both(cyc_blocked, cyc_phys_spec) is True

    rev = make_reverse_direction_scene()
    assert _solve_both(
        rev,
        QuestionSpec(
            question_family=QuestionFamily.PHYSICAL_REACHABILITY,
            graph_mode=GraphMode.PHYSICAL,
            answer_type=AnswerType.COMPONENT_SET,
            source_id="T01",
            template_id="phys_reach_v1",
        ),
    ) == []

    # Diamond with two equal-length shortest paths must fail UNIQUE_SHORTEST_PATH in both solvers
    diamond = make_diamond_equal_shortest_paths()
    uniq_spec = QuestionSpec(
        question_family=QuestionFamily.UNIQUE_SHORTEST_PATH,
        graph_mode=GraphMode.OPERATIONAL,
        answer_type=AnswerType.COMPONENT_PATH,
        source_id="T01",
        target_id="T02",
        template_id="unique_path_v1",
    )
    p_res = NetworkXSolver().solve(diamond, uniq_spec)
    s_res = NativePythonSolver().solve(diamond, uniq_spec)
    assert p_res.success is False
    assert s_res.success is False


def test_counting_and_state_recognition_both_solvers() -> None:
    scene = make_multi_source_multi_dest()
    count_spec = QuestionSpec(
        question_family=QuestionFamily.COMPONENT_COUNTING,
        graph_mode=GraphMode.SCENE,
        answer_type=AnswerType.INTEGER,
        parameters={
            "component_type": ComponentType.VALVE.value,
            "state": ComponentState.CLOSED.value,
        },
        template_id="count_state_v1",
    )
    state_spec = QuestionSpec(
        question_family=QuestionFamily.STATE_RECOGNITION,
        graph_mode=GraphMode.SCENE,
        answer_type=AnswerType.CATEGORICAL,
        target_id="V02",
        relevant_component_ids=["V02"],
        parameters={
            "component_type": ComponentType.VALVE.value,
            "allowed_choices": ["open", "closed"],
        },
        template_id="state_v1",
    )
    assert _solve_both(scene, count_spec) == 1
    assert _solve_both(scene, state_spec) == "closed"


def test_solvers_agree_across_all_generated_topology_families() -> None:
    for idx, family in enumerate(TopologyFamily):
        bundle = generate_validated_scene(
            seed=900 + idx,
            topology_family=family,
            difficulty=3,
        )
        specs = generate_eligible_specs_for_scene(bundle.scene)
        assert len(specs) >= 5
        for spec in specs:
            _solve_both(bundle.scene, spec)
