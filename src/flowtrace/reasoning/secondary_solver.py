"""Independent secondary deterministic solver implemented with pure Python algorithms.

This module intentionally does NOT import NetworkX or reuse any graph-construction,
state-filtering, or traversal code from `primary_solver.py`.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from flowtrace.schemas.question import GraphMode, QuestionFamily, QuestionSpec, SolverResult
from flowtrace.schemas.scene import (
    Component,
    ComponentState,
    ComponentType,
    ConnectionState,
    SceneGraph,
)
from flowtrace.schemas.task import UNREACHABLE_SENTINEL

_OPERATIONAL_STATE_TABLE: dict[ComponentType, ComponentState] = {
    ComponentType.SOURCE_TANK: ComponentState.ACTIVE,
    ComponentType.DESTINATION_TANK: ComponentState.ACTIVE,
    ComponentType.PUMP: ComponentState.ON,
    ComponentType.VALVE: ComponentState.OPEN,
    ComponentType.CHECK_VALVE: ComponentState.ACTIVE,
    ComponentType.JUNCTION: ComponentState.ACTIVE,
    ComponentType.FILTER: ComponentState.ACTIVE,
}


@dataclass(frozen=True, slots=True)
class _AdjacencyGraph:
    """Pure-Python directed adjacency representation."""

    nodes: frozenset[str]
    forward: dict[str, list[str]]
    reverse: dict[str, list[str]]
    types: dict[str, ComponentType]
    states: dict[str, ComponentState]


def _component_is_operational(comp: Component) -> bool:
    """Independently check component flow permission from documented operating rules."""
    required = _OPERATIONAL_STATE_TABLE.get(comp.component_type)
    return required is not None and comp.state == required


def _build_native_graph(
    scene: SceneGraph,
    *,
    operational: bool,
    masked_components: set[str] | None = None,
) -> _AdjacencyGraph:
    """Construct independent forward and reverse adjacency lists from `SceneGraph`."""
    masked = masked_components or set()
    active_nodes: set[str] = set()
    types: dict[str, ComponentType] = {}
    states: dict[str, ComponentState] = {}

    for comp in scene.components:
        types[comp.component_id] = comp.component_type
        states[comp.component_id] = comp.state
        if comp.component_id in masked:
            continue
        if not operational or _component_is_operational(comp):
            active_nodes.add(comp.component_id)

    forward: dict[str, list[str]] = {nid: [] for nid in active_nodes}
    reverse: dict[str, list[str]] = {nid: [] for nid in active_nodes}

    for conn in scene.connections:
        if operational and conn.state != ConnectionState.OPEN:
            continue
        u, v = conn.source_id, conn.target_id
        if u in active_nodes and v in active_nodes:
            if v not in forward[u]:
                forward[u].append(v)
            if u not in reverse[v]:
                reverse[v].append(u)

    for adj in (forward, reverse):
        for neighbors in adj.values():
            neighbors.sort()

    return _AdjacencyGraph(
        nodes=frozenset(active_nodes),
        forward=forward,
        reverse=reverse,
        types=types,
        states=states,
    )


def _bfs_reachable(adj: dict[str, list[str]], start: str) -> set[str]:
    """Return all nodes reachable from `start` via BFS (excluding `start` unless looped)."""
    if start not in adj:
        return set()
    visited: set[str] = set()
    queue: deque[str] = deque([start])
    seen_seed = {start}
    while queue:
        cur = queue.popleft()
        for nxt in adj[cur]:
            if nxt == start:
                visited.add(nxt)
            if nxt not in seen_seed:
                seen_seed.add(nxt)
                visited.add(nxt)
                queue.append(nxt)
    return visited


def _bfs_shortest_distance(adj: dict[str, list[str]], start: str, goal: str) -> int | None:
    """Return minimum edge distance from `start` to `goal` using BFS, or None."""
    if start not in adj or goal not in adj:
        return None
    if start == goal:
        return 0
    dist: dict[str, int] = {start: 0}
    queue: deque[str] = deque([start])
    while queue:
        cur = queue.popleft()
        d_cur = dist[cur]
        for nxt in adj[cur]:
            if nxt == goal:
                return d_cur + 1
            if nxt not in dist:
                dist[nxt] = d_cur + 1
                queue.append(nxt)
    return None


def _bfs_unique_shortest_path(
    adj: dict[str, list[str]],
    start: str,
    goal: str,
) -> tuple[list[str] | None, int]:
    """Use BFS level-DAG DP to count shortest paths and reconstruct if unique."""
    if start not in adj or goal not in adj:
        return None, 0
    if start == goal:
        return [start], 1

    dist: dict[str, int] = {start: 0}
    ways: dict[str, int] = {start: 1}
    pred: dict[str, str] = {}
    queue: deque[str] = deque([start])

    while queue:
        cur = queue.popleft()
        if goal in dist and dist[cur] >= dist[goal]:
            continue
        for nxt in adj[cur]:
            if nxt not in dist:
                dist[nxt] = dist[cur] + 1
                ways[nxt] = ways[cur]
                pred[nxt] = cur
                queue.append(nxt)
            elif dist[nxt] == dist[cur] + 1:
                ways[nxt] = min(2, ways[nxt] + ways[cur])

    total_ways = ways.get(goal, 0)
    if total_ways == 0:
        return None, 0
    if total_ways > 1:
        return None, total_ways

    path: list[str] = [goal]
    cur = goal
    while cur != start:
        cur = pred[cur]
        path.append(cur)
    path.reverse()
    return path, 1


def _has_at_least_k_simple_paths(
    adj: dict[str, list[str]],
    start: str,
    goal: str,
    *,
    min_routes: int = 2,
) -> bool:
    """Count distinct simple directed paths via bounded DFS, stopping at `min_routes`."""
    if start not in adj or goal not in adj or start == goal:
        return False

    found = 0
    on_path: set[str] = {start}

    def dfs(node: str) -> bool:
        nonlocal found
        if node == goal:
            found += 1
            return found >= min_routes
        for nxt in adj[node]:
            if nxt not in on_path:
                on_path.add(nxt)
                if dfs(nxt):
                    on_path.remove(nxt)
                    return True
                on_path.remove(nxt)
        return False

    dfs(start)
    return found >= min_routes


def _detect_cycle_three_color(adj: dict[str, list[str]]) -> bool:
    """Detect directed cycles using 3-color iterative/recursive DFS visitation states."""
    # 0 = unvisited, 1 = visiting (on recursion stack), 2 = finished
    color: dict[str, int] = {n: 0 for n in adj}

    for root in sorted(adj):
        if color[root] != 0:
            continue
        stack: list[tuple[str, int]] = [(root, 0)]
        color[root] = 1
        while stack:
            node, idx = stack[-1]
            neighbors = adj[node]
            if idx < len(neighbors):
                stack[-1] = (node, idx + 1)
                nxt = neighbors[idx]
                c_nxt = color[nxt]
                if c_nxt == 1:
                    return True
                if c_nxt == 0:
                    color[nxt] = 1
                    stack.append((nxt, 0))
            else:
                color[node] = 2
                stack.pop()
    return False


class NativePythonSolver:
    """Independent pure-Python solver using explicit adjacency lists, BFS, and DFS."""

    name = "native_python_secondary"

    def solve(self, scene: SceneGraph, spec: QuestionSpec) -> SolverResult:
        """Independently compute the canonical answer for `spec` on `scene`."""
        operational = spec.graph_mode == GraphMode.OPERATIONAL
        all_ids = {c.component_id for c in scene.components}

        try:
            family = spec.question_family

            if family == QuestionFamily.COMPONENT_COUNTING:
                ctype = ComponentType(spec.parameters["component_type"])
                raw_state = spec.parameters.get("state")
                target_state = ComponentState(raw_state) if raw_state is not None else None
                total = 0
                for comp in scene.components:
                    if comp.component_type == ctype and (
                        target_state is None or comp.state == target_state
                    ):
                        total += 1
                return SolverResult(solver_name=self.name, success=True, answer=total)

            if family == QuestionFamily.STATE_RECOGNITION:
                cid = spec.target_id or spec.relevant_component_ids[0]
                for comp in scene.components:
                    if comp.component_id == cid:
                        return SolverResult(
                            solver_name=self.name, success=True, answer=comp.state.value
                        )
                return SolverResult(
                    solver_name=self.name, success=False, error=f"Unknown component_id: {cid!r}."
                )

            if family == QuestionFamily.DIRECT_CONNECTIVITY:
                if not spec.source_id or spec.source_id not in all_ids:
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error=f"Unknown source_id: {spec.source_id!r}.",
                    )
                direction = str(spec.parameters.get("direction", "downstream"))
                graph = _build_native_graph(scene, operational=False)
                if direction == "downstream":
                    ans = list(graph.forward[spec.source_id])
                elif direction == "upstream":
                    ans = list(graph.reverse[spec.source_id])
                else:
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error=f"Unsupported direction: {direction!r}.",
                    )
                return SolverResult(solver_name=self.name, success=True, answer=ans)

            if family in (
                QuestionFamily.PHYSICAL_REACHABILITY,
                QuestionFamily.OPERATIONAL_REACHABILITY,
            ):
                if not spec.source_id or spec.source_id not in all_ids:
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error=f"Unknown source_id: {spec.source_id!r}.",
                    )
                use_op = family == QuestionFamily.OPERATIONAL_REACHABILITY
                graph = _build_native_graph(scene, operational=use_op)
                reached = _bfs_reachable(graph.forward, spec.source_id)
                dests = sorted(
                    nid
                    for nid in reached
                    if nid != spec.source_id and graph.types[nid] == ComponentType.DESTINATION_TANK
                )
                return SolverResult(solver_name=self.name, success=True, answer=dests)

            if family == QuestionFamily.MULTI_HOP_PATH:
                if (
                    not spec.source_id
                    or not spec.target_id
                    or spec.source_id not in all_ids
                    or spec.target_id not in all_ids
                ):
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error="MULTI_HOP_PATH requires valid source_id and target_id.",
                    )
                graph = _build_native_graph(scene, operational=operational)
                dist = _bfs_shortest_distance(graph.forward, spec.source_id, spec.target_id)
                ans = UNREACHABLE_SENTINEL if dist is None else dist
                return SolverResult(solver_name=self.name, success=True, answer=ans)

            if family == QuestionFamily.ALTERNATIVE_ROUTING:
                if (
                    not spec.source_id
                    or not spec.target_id
                    or spec.source_id not in all_ids
                    or spec.target_id not in all_ids
                ):
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error="ALTERNATIVE_ROUTING requires valid source_id and target_id.",
                    )
                min_routes = int(spec.parameters.get("min_routes", 2))
                graph = _build_native_graph(scene, operational=operational)
                has_alt = _has_at_least_k_simple_paths(
                    graph.forward, spec.source_id, spec.target_id, min_routes=min_routes
                )
                return SolverResult(solver_name=self.name, success=True, answer=has_alt)

            if family == QuestionFamily.CRITICAL_COMPONENT:
                if (
                    not spec.source_id
                    or not spec.target_id
                    or spec.source_id not in all_ids
                    or spec.target_id not in all_ids
                ):
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error="CRITICAL_COMPONENT requires valid source_id and target_id.",
                    )
                base_graph = _build_native_graph(scene, operational=True)
                dist_ok = _bfs_shortest_distance(
                    base_graph.forward, spec.source_id, spec.target_id
                )
                if dist_ok is None:
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error=(
                            f"Target {spec.target_id!r} is not currently operationally "
                            f"reachable from {spec.source_id!r}."
                        ),
                    )

                ctype = ComponentType(
                    spec.parameters.get("candidate_type", ComponentType.VALVE.value)
                )
                candidates = sorted(
                    comp.component_id
                    for comp in scene.components
                    if comp.component_type == ctype
                    and _component_is_operational(comp)
                    and comp.component_id not in (spec.source_id, spec.target_id)
                )
                critical: list[str] = []
                for cid in candidates:
                    masked_graph = _build_native_graph(
                        scene, operational=True, masked_components={cid}
                    )
                    if (
                        _bfs_shortest_distance(
                            masked_graph.forward, spec.source_id, spec.target_id
                        )
                        is None
                    ):
                        critical.append(cid)
                return SolverResult(solver_name=self.name, success=True, answer=critical)

            if family == QuestionFamily.DIRECTED_CYCLE_DETECTION:
                graph = _build_native_graph(scene, operational=operational)
                has_cyc = _detect_cycle_three_color(graph.forward)
                return SolverResult(solver_name=self.name, success=True, answer=has_cyc)

            if family == QuestionFamily.UPSTREAM_DEPENDENCY:
                if not spec.target_id or spec.target_id not in all_ids:
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error=f"Unknown target_id: {spec.target_id!r}.",
                    )
                graph = _build_native_graph(scene, operational=operational)
                anc = _bfs_reachable(graph.reverse, spec.target_id)
                srcs = sorted(
                    nid
                    for nid in anc
                    if nid != spec.target_id and graph.types[nid] == ComponentType.SOURCE_TANK
                )
                return SolverResult(solver_name=self.name, success=True, answer=srcs)

            if family == QuestionFamily.UNIQUE_SHORTEST_PATH:
                if (
                    not spec.source_id
                    or not spec.target_id
                    or spec.source_id not in all_ids
                    or spec.target_id not in all_ids
                ):
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error="UNIQUE_SHORTEST_PATH requires valid source_id and target_id.",
                    )
                graph = _build_native_graph(scene, operational=operational)
                path, count = _bfs_unique_shortest_path(
                    graph.forward, spec.source_id, spec.target_id
                )
                if path is None:
                    return SolverResult(
                        solver_name=self.name,
                        success=False,
                        error=f"Shortest path is not unique or unreachable (count={count}).",
                        details={"shortest_path_count": count},
                    )
                return SolverResult(solver_name=self.name, success=True, answer=path)

            return SolverResult(
                solver_name=self.name,
                success=False,
                error=f"Unsupported question family: {family!r}.",
            )
        except (KeyError, ValueError) as exc:
            return SolverResult(solver_name=self.name, success=False, error=str(exc))
