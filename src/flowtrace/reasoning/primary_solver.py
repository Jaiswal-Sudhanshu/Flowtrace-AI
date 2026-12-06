"""Primary deterministic graph solver implemented with NetworkX."""

from __future__ import annotations

import itertools

import networkx as nx

from flowtrace.schemas.question import GraphMode, QuestionFamily, QuestionSpec, SolverResult
from flowtrace.schemas.scene import (
    Component,
    ComponentState,
    ComponentType,
    ConnectionState,
    SceneGraph,
)
from flowtrace.schemas.task import UNREACHABLE_SENTINEL


def build_physical_graph(scene: SceneGraph) -> nx.DiGraph:
    """Construct the full directed physical graph ignoring operating states."""
    graph = nx.DiGraph()
    for comp in scene.components:
        graph.add_node(
            comp.component_id,
            component_type=comp.component_type,
            state=comp.state,
        )
    for conn in scene.connections:
        graph.add_edge(
            conn.source_id,
            conn.target_id,
            connection_id=conn.connection_id,
            role=conn.role,
            state=conn.state,
        )
    return graph


def build_operational_graph(
    scene: SceneGraph,
    *,
    blocked_override: set[str] | None = None,
) -> nx.DiGraph:
    """Construct the directed operational graph retaining only flow-permitting nodes/edges."""
    blocked = blocked_override or set()
    cmap: dict[str, Component] = scene.component_map()
    graph = nx.DiGraph()

    for comp in scene.components:
        if comp.component_id not in blocked and comp.permits_flow():
            graph.add_node(
                comp.component_id,
                component_type=comp.component_type,
                state=comp.state,
            )

    for conn in scene.connections:
        if conn.state != ConnectionState.OPEN:
            continue
        if conn.source_id in graph and conn.target_id in graph:
            src_c = cmap[conn.source_id]
            dst_c = cmap[conn.target_id]
            if conn.permits_flow(src_c, dst_c):
                graph.add_edge(
                    conn.source_id,
                    conn.target_id,
                    connection_id=conn.connection_id,
                    role=conn.role,
                )
    return graph


def _select_graph(scene: SceneGraph, operational: bool) -> nx.DiGraph:
    return build_operational_graph(scene) if operational else build_physical_graph(scene)


def count_components(
    scene: SceneGraph,
    component_type: ComponentType,
    state: ComponentState | None = None,
) -> int:
    """Count components matching `component_type` and optional `state`."""
    return sum(
        1
        for comp in scene.components
        if comp.component_type == component_type and (state is None or comp.state == state)
    )


def get_component_state(scene: SceneGraph, component_id: str) -> str:
    """Return the operating state string for `component_id`."""
    cmap = scene.component_map()
    if component_id not in cmap:
        raise KeyError(f"Unknown component_id: {component_id!r}.")
    return cmap[component_id].state.value


def direct_connections(
    scene: SceneGraph,
    component_id: str,
    *,
    direction: str = "downstream",
) -> list[str]:
    """Return sorted direct physical neighbors downstream or upstream of `component_id`."""
    graph = build_physical_graph(scene)
    if component_id not in graph:
        raise KeyError(f"Unknown component_id: {component_id!r}.")
    if direction == "downstream":
        return sorted(graph.successors(component_id))
    if direction == "upstream":
        return sorted(graph.predecessors(component_id))
    raise ValueError(f"Unsupported direction: {direction!r}.")


def is_reachable(
    scene: SceneGraph,
    source_id: str,
    target_id: str,
    *,
    operational: bool = True,
) -> bool:
    """Return True iff `target_id` is reachable from `source_id` along directed edges."""
    cmap = scene.component_map()
    if source_id not in cmap or target_id not in cmap:
        raise KeyError(f"Unknown component endpoint in ({source_id!r}, {target_id!r}).")
    graph = _select_graph(scene, operational)
    if source_id not in graph or target_id not in graph:
        return False
    return nx.has_path(graph, source_id, target_id)


def downstream_components(
    scene: SceneGraph,
    source_id: str,
    *,
    operational: bool = True,
) -> list[str]:
    """Return sorted component IDs reachable downstream from `source_id` (excluding self)."""
    cmap = scene.component_map()
    if source_id not in cmap:
        raise KeyError(f"Unknown source_id: {source_id!r}.")
    graph = _select_graph(scene, operational)
    if source_id not in graph:
        return []
    return sorted(nx.descendants(graph, source_id))


def upstream_components(
    scene: SceneGraph,
    target_id: str,
    *,
    operational: bool = True,
) -> list[str]:
    """Return sorted component IDs that can reach `target_id` (excluding self)."""
    cmap = scene.component_map()
    if target_id not in cmap:
        raise KeyError(f"Unknown target_id: {target_id!r}.")
    graph = _select_graph(scene, operational)
    if target_id not in graph:
        return []
    return sorted(nx.ancestors(graph, target_id))


def reachable_destinations(
    scene: SceneGraph,
    source_id: str,
    *,
    operational: bool = True,
) -> list[str]:
    """Return sorted `destination_tank` IDs reachable from `source_id`."""
    desc = set(downstream_components(scene, source_id, operational=operational))
    return sorted(
        comp.component_id
        for comp in scene.components
        if comp.component_type == ComponentType.DESTINATION_TANK and comp.component_id in desc
    )


def upstream_sources(
    scene: SceneGraph,
    target_id: str,
    *,
    operational: bool = True,
) -> list[str]:
    """Return sorted `source_tank` IDs that can reach `target_id`."""
    anc = set(upstream_components(scene, target_id, operational=operational))
    return sorted(
        comp.component_id
        for comp in scene.components
        if comp.component_type == ComponentType.SOURCE_TANK and comp.component_id in anc
    )


def shortest_hop_count(
    scene: SceneGraph,
    source_id: str,
    target_id: str,
    *,
    operational: bool = True,
) -> int | str:
    """Return minimum edge hop count from `source_id` to `target_id`, or UNREACHABLE."""
    cmap = scene.component_map()
    if source_id not in cmap or target_id not in cmap:
        raise KeyError(f"Unknown component endpoint in ({source_id!r}, {target_id!r}).")
    graph = _select_graph(scene, operational)
    if source_id not in graph or target_id not in graph:
        return UNREACHABLE_SENTINEL
    try:
        return int(nx.shortest_path_length(graph, source=source_id, target=target_id))
    except nx.NetworkXNoPath:
        return UNREACHABLE_SENTINEL


def unique_shortest_path(
    scene: SceneGraph,
    source_id: str,
    target_id: str,
    *,
    operational: bool = True,
) -> tuple[list[str] | None, int]:
    """Return `(shortest_path, count)` where `shortest_path` is set iff count == 1."""
    cmap = scene.component_map()
    if source_id not in cmap or target_id not in cmap:
        raise KeyError(f"Unknown component endpoint in ({source_id!r}, {target_id!r}).")
    graph = _select_graph(scene, operational)
    if (
        source_id not in graph
        or target_id not in graph
        or not nx.has_path(graph, source_id, target_id)
    ):
        return None, 0

    # Cap enumeration at 2 shortest paths to avoid unnecessary explosion while checking uniqueness
    paths = list(itertools.islice(nx.all_shortest_paths(graph, source_id, target_id), 2))
    if len(paths) == 1:
        return list(paths[0]), 1
    return None, len(paths)


def has_alternative_simple_routes(
    scene: SceneGraph,
    source_id: str,
    target_id: str,
    *,
    operational: bool = True,
    min_routes: int = 2,
) -> bool:
    """Return True iff at least `min_routes` distinct simple directed paths exist."""
    cmap = scene.component_map()
    if source_id not in cmap or target_id not in cmap:
        raise KeyError(f"Unknown component endpoint in ({source_id!r}, {target_id!r}).")
    graph = _select_graph(scene, operational)
    if source_id not in graph or target_id not in graph:
        return False
    if source_id == target_id:
        return False
    paths = list(itertools.islice(nx.all_simple_paths(graph, source_id, target_id), min_routes))
    return len(paths) >= min_routes


def count_simple_routes_bounded(
    scene: SceneGraph,
    source_id: str,
    target_id: str,
    *,
    operational: bool = True,
    limit: int = 10,
) -> int:
    """Count simple directed paths up to `limit`."""
    graph = _select_graph(scene, operational)
    if source_id not in graph or target_id not in graph or source_id == target_id:
        return 0
    return sum(1 for _ in itertools.islice(nx.all_simple_paths(graph, source_id, target_id), limit))


def critical_components(
    scene: SceneGraph,
    source_id: str,
    target_id: str,
    *,
    candidate_type: ComponentType = ComponentType.VALVE,
) -> list[str]:
    """Return sorted operational `candidate_type` IDs whose removal breaks reachability."""
    if not is_reachable(scene, source_id, target_id, operational=True):
        raise ValueError(
            f"Target {target_id!r} is not currently operationally reachable from {source_id!r}."
        )

    candidates = [
        comp.component_id
        for comp in scene.components
        if comp.component_type == candidate_type
        and comp.permits_flow()
        and comp.component_id not in (source_id, target_id)
    ]

    critical: list[str] = []
    for cid in sorted(candidates):
        g_masked = build_operational_graph(scene, blocked_override={cid})
        if source_id not in g_masked or target_id not in g_masked or not nx.has_path(
            g_masked, source_id, target_id
        ):
            critical.append(cid)
    return critical


def has_directed_cycle(scene: SceneGraph, *, operational: bool = True) -> bool:
    """Return True iff the selected graph contains at least one directed cycle."""
    graph = _select_graph(scene, operational)
    return not nx.is_directed_acyclic_graph(graph)


class NetworkXSolver:
    """Primary solver backed by NetworkX directed graph algorithms."""

    name = "networkx_primary"

    def solve(self, scene: SceneGraph, spec: QuestionSpec) -> SolverResult:
        """Deterministically evaluate a structured QuestionSpec against a SceneGraph."""
        operational = spec.graph_mode == GraphMode.OPERATIONAL
        try:
            family = spec.question_family

            if family == QuestionFamily.COMPONENT_COUNTING:
                ctype = ComponentType(spec.parameters["component_type"])
                raw_state = spec.parameters.get("state")
                state = ComponentState(raw_state) if raw_state is not None else None
                ans = count_components(scene, ctype, state=state)
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=ans,
                    explanation=f"Counted {ans} components of type {ctype.value}.",
                )

            if family == QuestionFamily.STATE_RECOGNITION:
                cid = spec.target_id or spec.relevant_component_ids[0]
                ans_state = get_component_state(scene, cid)
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=ans_state,
                    explanation=f"Component {cid} has state {ans_state}.",
                )

            if family == QuestionFamily.DIRECT_CONNECTIVITY:
                if not spec.source_id:
                    raise ValueError("DIRECT_CONNECTIVITY requires source_id.")
                direction = str(spec.parameters.get("direction", "downstream"))
                neighbors = direct_connections(scene, spec.source_id, direction=direction)
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=neighbors,
                    explanation=f"Direct {direction} neighbors of {spec.source_id}: {neighbors}.",
                )

            if family == QuestionFamily.PHYSICAL_REACHABILITY:
                if not spec.source_id:
                    raise ValueError("PHYSICAL_REACHABILITY requires source_id.")
                dests = reachable_destinations(scene, spec.source_id, operational=False)
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=dests,
                    explanation=f"Physical destinations from {spec.source_id}: {dests}.",
                )

            if family == QuestionFamily.OPERATIONAL_REACHABILITY:
                if not spec.source_id:
                    raise ValueError("OPERATIONAL_REACHABILITY requires source_id.")
                dests = reachable_destinations(scene, spec.source_id, operational=True)
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=dests,
                    explanation=f"Operational destinations from {spec.source_id}: {dests}.",
                )

            if family == QuestionFamily.MULTI_HOP_PATH:
                if not spec.source_id or not spec.target_id:
                    raise ValueError("MULTI_HOP_PATH requires source_id and target_id.")
                hops = shortest_hop_count(
                    scene, spec.source_id, spec.target_id, operational=operational
                )
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=hops,
                    explanation=f"Minimum hop count {spec.source_id}->{spec.target_id}: {hops}.",
                )

            if family == QuestionFamily.ALTERNATIVE_ROUTING:
                if not spec.source_id or not spec.target_id:
                    raise ValueError("ALTERNATIVE_ROUTING requires source_id and target_id.")
                min_routes = int(spec.parameters.get("min_routes", 2))
                has_alt = has_alternative_simple_routes(
                    scene,
                    spec.source_id,
                    spec.target_id,
                    operational=operational,
                    min_routes=min_routes,
                )
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=has_alt,
                    explanation=(
                        f"At least {min_routes} simple routes "
                        f"{spec.source_id}->{spec.target_id}: {has_alt}."
                    ),
                )

            if family == QuestionFamily.CRITICAL_COMPONENT:
                if not spec.source_id or not spec.target_id:
                    raise ValueError("CRITICAL_COMPONENT requires source_id and target_id.")
                ctype = ComponentType(
                    spec.parameters.get("candidate_type", ComponentType.VALVE.value)
                )
                crit = critical_components(
                    scene, spec.source_id, spec.target_id, candidate_type=ctype
                )
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=crit,
                    explanation=(
                        f"Critical {ctype.value} components for "
                        f"{spec.source_id}->{spec.target_id}: {crit}."
                    ),
                )

            if family == QuestionFamily.DIRECTED_CYCLE_DETECTION:
                cyc = has_directed_cycle(scene, operational=operational)
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=cyc,
                    explanation=f"Directed cycle present (operational={operational}): {cyc}.",
                )

            if family == QuestionFamily.UPSTREAM_DEPENDENCY:
                if not spec.target_id:
                    raise ValueError("UPSTREAM_DEPENDENCY requires target_id.")
                srcs = upstream_sources(scene, spec.target_id, operational=operational)
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=srcs,
                    explanation=f"Upstream supply sources for {spec.target_id}: {srcs}.",
                )

            if family == QuestionFamily.UNIQUE_SHORTEST_PATH:
                if not spec.source_id or not spec.target_id:
                    raise ValueError("UNIQUE_SHORTEST_PATH requires source_id and target_id.")
                path, count = unique_shortest_path(
                    scene, spec.source_id, spec.target_id, operational=operational
                )
                if path is None:
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error=f"Shortest path is not unique or unreachable (count={count}).",
                        details={"shortest_path_count": count},
                    )
                return SolverResult(
                    solver_name=self.name,
                    success=True,
                    answer=path,
                    explanation=f"Unique shortest path {spec.source_id}->{spec.target_id}: {path}.",
                )

            return SolverResult(
                solver_name=self.name,
                success=False,
                error=f"Unsupported question family: {family!r}.",
            )
        except (KeyError, ValueError) as exc:
            return SolverResult(
                solver_name=self.name,
                success=False,
                error=str(exc),
            )
