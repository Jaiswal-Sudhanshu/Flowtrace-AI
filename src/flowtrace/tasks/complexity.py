"""Task-level structural complexity proxy computation."""

from __future__ import annotations

from flowtrace.reasoning.primary_solver import (
    build_operational_graph,
    build_physical_graph,
    count_simple_routes_bounded,
    has_directed_cycle,
    shortest_hop_count,
)
from flowtrace.schemas.question import (
    GraphMode,
    QuestionFamily,
    QuestionSpec,
    TaskComplexityMetadata,
)
from flowtrace.schemas.scene import ComponentType, SceneGraph
from flowtrace.schemas.task import UNREACHABLE_SENTINEL, ReferenceAnswerValue

_STATEFUL_TYPES = frozenset(
    {
        ComponentType.PUMP,
        ComponentType.VALVE,
        ComponentType.CHECK_VALVE,
        ComponentType.FILTER,
    }
)


def compute_task_complexity(
    scene: SceneGraph,
    spec: QuestionSpec,
    reference_answer: ReferenceAnswerValue,
) -> TaskComplexityMetadata:
    """Compute reproducible structural complexity metrics for a validated task."""
    total_nodes = len(scene.components)
    g_phys = build_physical_graph(scene)
    g_op = build_operational_graph(scene)
    use_op = spec.graph_mode == GraphMode.OPERATIONAL
    active_graph = g_op if use_op else g_phys

    branch_count = sum(1 for n in active_graph.nodes if active_graph.out_degree(n) > 1)
    has_cycle = has_directed_cycle(scene, operational=use_op)

    min_path_len: int | None = None
    alt_paths: int | None = None
    relevant_ids: set[str] = set(spec.relevant_component_ids)
    if spec.source_id:
        relevant_ids.add(spec.source_id)
    if spec.target_id:
        relevant_ids.add(spec.target_id)

    family = spec.question_family
    if family == QuestionFamily.COMPONENT_COUNTING:
        ctype = ComponentType(spec.parameters["component_type"])
        matched = [c.component_id for c in scene.components if c.component_type == ctype]
        relevant_ids.update(matched)
        depth = 1
    elif family == QuestionFamily.STATE_RECOGNITION:
        depth = 1
    elif family == QuestionFamily.DIRECT_CONNECTIVITY:
        if isinstance(reference_answer, list):
            relevant_ids.update(reference_answer)
        depth = 2
    elif family == QuestionFamily.DIRECTED_CYCLE_DETECTION:
        relevant_ids.update(active_graph.nodes)
        depth = 3 if has_cycle else 2
    elif spec.source_id and spec.target_id:
        hops = shortest_hop_count(scene, spec.source_id, spec.target_id, operational=use_op)
        if isinstance(hops, int):
            min_path_len = hops
        alt_paths = count_simple_routes_bounded(
            scene, spec.source_id, spec.target_id, operational=use_op, limit=10
        )
        if isinstance(reference_answer, list):
            relevant_ids.update(reference_answer)
        depth = max(2, hops if isinstance(hops, int) and hops != UNREACHABLE_SENTINEL else 3)
    else:
        # Reachability / upstream dependency over full reachable subgraph
        if isinstance(reference_answer, list):
            relevant_ids.update(reference_answer)
        depth = max(2, min(6, 1 + branch_count + (1 if use_op else 0)))

    cmap = scene.component_map()
    relevant_stateful = sum(
        1
        for cid in relevant_ids
        if cid in cmap and cmap[cid].component_type in _STATEFUL_TYPES
    )
    rel_count = min(total_nodes, max(1, len(relevant_ids)))
    distractors = max(0, total_nodes - rel_count)

    return TaskComplexityMetadata(
        reasoning_depth=depth,
        min_relevant_path_length=min_path_len,
        branch_count=branch_count,
        relevant_state_dependent_components=relevant_stateful,
        alternative_path_count=alt_paths,
        relevant_component_count=rel_count,
        distractor_component_count=distractors,
        has_directed_cycle=has_cycle,
    )
