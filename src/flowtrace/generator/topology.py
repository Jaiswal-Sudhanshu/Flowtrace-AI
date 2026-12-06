"""Constructive procedural generators for all six industrial topology families."""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field

import networkx as nx

from flowtrace import __version__
from flowtrace.generator.difficulty import DifficultyProfile, get_difficulty_profile
from flowtrace.schemas.generation import StructuralMetrics, TopologyFamily
from flowtrace.schemas.scene import (
    Component,
    ComponentState,
    ComponentType,
    Connection,
    ConnectionRole,
    ConnectionState,
    Point2D,
    SceneGraph,
)
from flowtrace.seed import SeedContext


@dataclass
class _DraftNode:
    component_id: str
    component_type: ComponentType
    state: ComponentState
    stage: int
    branch_hint: int = 0
    attributes: dict[str, object] = field(default_factory=dict)


@dataclass
class _DraftEdge:
    connection_id: str
    source_id: str
    target_id: str
    role: ConnectionRole = ConnectionRole.PIPELINE
    state: ConnectionState = ConnectionState.OPEN
    is_back_edge: bool = False


class _GraphBuilder:
    """Incremental constructive builder ensuring neutral IDs and valid states."""

    def __init__(self, rng: random.Random, profile: DifficultyProfile) -> None:
        self.rng = rng
        self.profile = profile
        self.nodes: dict[str, _DraftNode] = {}
        self.edges: list[_DraftEdge] = []
        self._counters: dict[ComponentType, int] = {t: 0 for t in ComponentType}
        self._tank_counter = 0
        self._edge_counter = 0

    def _next_id(self, ctype: ComponentType) -> str:
        if ctype in (ComponentType.SOURCE_TANK, ComponentType.DESTINATION_TANK):
            self._tank_counter += 1
            return f"T{self._tank_counter:02d}"
        self._counters[ctype] += 1
        prefix_map = {
            ComponentType.PUMP: "P",
            ComponentType.VALVE: "V",
            ComponentType.CHECK_VALVE: "CV",
            ComponentType.JUNCTION: "J",
            ComponentType.FILTER: "F",
        }
        return f"{prefix_map[ctype]}{self._counters[ctype]:02d}"

    def _choose_state(self, ctype: ComponentType) -> ComponentState:
        p = self.profile
        if ctype == ComponentType.SOURCE_TANK:
            return (
                ComponentState.EMPTY
                if p.level >= 4 and self.rng.random() < 0.10
                else ComponentState.ACTIVE
            )
        if ctype == ComponentType.DESTINATION_TANK:
            return (
                ComponentState.FULL
                if p.level >= 4 and self.rng.random() < 0.10
                else ComponentState.ACTIVE
            )
        if ctype == ComponentType.PUMP:
            r = self.rng.random()
            if r < p.off_pump_prob:
                return ComponentState.OFF
            if p.level >= 3 and r < p.off_pump_prob + 0.08:
                return ComponentState.FAULT
            return ComponentState.ON
        if ctype == ComponentType.VALVE:
            r = self.rng.random()
            if r < p.closed_valve_prob:
                return ComponentState.CLOSED
            if p.level >= 4 and r < p.closed_valve_prob + 0.06:
                return ComponentState.FAULT
            return ComponentState.OPEN
        if ctype == ComponentType.CHECK_VALVE:
            return (
                ComponentState.BLOCKED
                if self.rng.random() < p.blocked_prob
                else ComponentState.ACTIVE
            )
        if ctype == ComponentType.FILTER:
            return (
                ComponentState.BLOCKED
                if self.rng.random() < p.blocked_prob
                else ComponentState.ACTIVE
            )
        if ctype == ComponentType.JUNCTION:
            return ComponentState.ACTIVE
        raise ValueError(f"Unsupported component type: {ctype!r}")

    def add_node(
        self,
        ctype: ComponentType,
        stage: int,
        branch_hint: int = 0,
        *,
        state: ComponentState | None = None,
    ) -> str:
        cid = self._next_id(ctype)
        resolved_state = state if state is not None else self._choose_state(ctype)
        self.nodes[cid] = _DraftNode(
            component_id=cid,
            component_type=ctype,
            state=resolved_state,
            stage=stage,
            branch_hint=branch_hint,
        )
        return cid

    def add_edge(
        self,
        source_id: str,
        target_id: str,
        *,
        role: ConnectionRole = ConnectionRole.PIPELINE,
        is_back_edge: bool = False,
    ) -> str:
        if source_id == target_id:
            raise ValueError(f"Self-loop refused on {source_id}.")
        for existing in self.edges:
            if existing.source_id == source_id and existing.target_id == target_id:
                return existing.connection_id
        self._edge_counter += 1
        eid = f"E{self._edge_counter:02d}"
        self.edges.append(
            _DraftEdge(
                connection_id=eid,
                source_id=source_id,
                target_id=target_id,
                role=role,
                state=ConnectionState.OPEN,
                is_back_edge=is_back_edge,
            )
        )
        return eid

    def _pick_inline_type(self, prev_type: ComponentType | None) -> ComponentType:
        candidates = [ComponentType.VALVE, ComponentType.PUMP]
        if self.profile.allow_check_valves:
            candidates.append(ComponentType.CHECK_VALVE)
        if self.profile.allow_filters:
            candidates.append(ComponentType.FILTER)

        if prev_type in (ComponentType.CHECK_VALVE, ComponentType.FILTER) and len(candidates) > 2:
            candidates = [c for c in candidates if c != prev_type]
        return self.rng.choice(candidates)

    def connect_chain(
        self,
        start_id: str,
        end_id: str,
        inline_count: int,
        *,
        start_stage: int,
        branch_hint: int = 0,
        role: ConnectionRole = ConnectionRole.PIPELINE,
        is_back_edge: bool = False,
        force_types: list[ComponentType] | None = None,
    ) -> list[str]:
        """Connect `start_id` to `end_id` via `inline_count` generated process nodes."""
        if inline_count <= 0:
            self.add_edge(start_id, end_id, role=role, is_back_edge=is_back_edge)
            return []

        created: list[str] = []
        prev_id = start_id
        prev_type: ComponentType | None = None
        for step in range(inline_count):
            if force_types and step < len(force_types):
                ctype = force_types[step]
            else:
                ctype = self._pick_inline_type(prev_type)
            stage = start_stage + step if not is_back_edge else start_stage - step
            nid = self.add_node(ctype, stage=stage, branch_hint=branch_hint)
            self.add_edge(prev_id, nid, role=role, is_back_edge=is_back_edge)
            created.append(nid)
            prev_id = nid
            prev_type = ctype
        self.add_edge(prev_id, end_id, role=role, is_back_edge=is_back_edge)
        return created

    def node_count(self) -> int:
        return len(self.nodes)


def _distribute_budget(total: int, slots: int, rng: random.Random, min_each: int = 1) -> list[int]:
    """Randomly partition `total` integer units across `slots` buckets."""
    if slots <= 0:
        return []
    base = [min_each] * slots
    remaining = max(0, total - min_each * slots)
    for _ in range(remaining):
        base[rng.randrange(slots)] += 1
    return base


def _build_linear(builder: _GraphBuilder, target: int) -> None:
    src = builder.add_node(ComponentType.SOURCE_TANK, stage=0, branch_hint=0)
    inline_n = max(2, target - 2)
    dst = builder.add_node(ComponentType.DESTINATION_TANK, stage=inline_n + 1, branch_hint=0)
    forced = [ComponentType.PUMP, ComponentType.VALVE]
    builder.connect_chain(src, dst, inline_n, start_stage=1, force_types=forced)


def _build_parallel_branching(builder: _GraphBuilder, target: int) -> None:
    rng = builder.rng
    p = builder.profile
    num_dest = rng.randint(max(2, p.min_destinations), max(2, p.max_destinations))
    if target <= 7:
        num_dest = 2
    elif target <= 12:
        num_dest = min(num_dest, 3)

    src = builder.add_node(ComponentType.SOURCE_TANK, stage=0, branch_hint=0)
    lead_len = 1 if target >= 9 else 0
    split_stage = 1 + lead_len
    j_split = builder.add_node(ComponentType.JUNCTION, stage=split_stage, branch_hint=0)
    builder.connect_chain(src, j_split, lead_len, start_stage=1, force_types=[ComponentType.PUMP])

    # Optionally add a second split layer at higher difficulty
    use_sub_split = target >= 14 and num_dest >= 3
    if use_sub_split:
        sub_j = builder.add_node(ComponentType.JUNCTION, stage=split_stage + 2, branch_hint=1)
        dest_ids = [
            builder.add_node(ComponentType.DESTINATION_TANK, stage=split_stage + 5, branch_hint=i)
            for i in range(num_dest)
        ]
        fixed_used = builder.node_count()
        inline_budget = max(num_dest + 1, target - fixed_used)
        legs = num_dest + 1
        counts = _distribute_budget(inline_budget, legs, rng, min_each=1)
        # First branch goes straight to dest 0
        builder.connect_chain(
            j_split,
            dest_ids[0],
            counts[0],
            start_stage=split_stage + 1,
            branch_hint=0,
            force_types=[ComponentType.VALVE],
        )
        # Second branch goes to sub_j
        builder.connect_chain(
            j_split,
            sub_j,
            counts[1],
            start_stage=split_stage + 1,
            branch_hint=1,
            force_types=[ComponentType.PUMP],
        )
        for idx, dst in enumerate(dest_ids[1:], start=2):
            builder.connect_chain(
                sub_j,
                dst,
                counts[idx],
                start_stage=split_stage + 3,
                branch_hint=idx - 1,
                force_types=[ComponentType.VALVE],
            )
    else:
        dest_ids = [
            builder.add_node(ComponentType.DESTINATION_TANK, stage=split_stage + 3, branch_hint=i)
            for i in range(num_dest)
        ]
        inline_budget = max(num_dest, target - builder.node_count())
        counts = _distribute_budget(inline_budget, num_dest, rng, min_each=1)
        for idx, dst in enumerate(dest_ids):
            builder.connect_chain(
                j_split,
                dst,
                counts[idx],
                start_stage=split_stage + 1,
                branch_hint=idx,
                force_types=[ComponentType.VALVE if idx % 2 == 0 else ComponentType.PUMP],
            )


def _build_bypass(builder: _GraphBuilder, target: int) -> None:
    rng = builder.rng
    num_bypasses = 2 if target >= 18 else 1
    num_sources = 2 if target >= 24 else 1
    num_dests = 2 if target >= 22 else 1

    sources = [
        builder.add_node(ComponentType.SOURCE_TANK, stage=0, branch_hint=i)
        for i in range(num_sources)
    ]
    j_split = builder.add_node(ComponentType.JUNCTION, stage=2, branch_hint=0)
    j_merge = builder.add_node(ComponentType.JUNCTION, stage=5, branch_hint=0)
    dests = [
        builder.add_node(ComponentType.DESTINATION_TANK, stage=7, branch_hint=i)
        for i in range(num_dests)
    ]

    fixed = builder.node_count()
    remaining = max(2 + num_bypasses, target - fixed)

    # Reserve at least 1 inline node per bypass and 1-2 on primary
    slots = num_sources + 1 + num_bypasses + num_dests
    min_per_slot = [1 if num_sources > 1 else 0] * num_sources
    min_per_slot.append(1)  # primary
    min_per_slot.extend([1] * num_bypasses)
    min_per_slot.extend([1 if num_dests > 1 else 0] * num_dests)

    base_sum = sum(min_per_slot)
    extra = max(0, remaining - base_sum)
    for _ in range(extra):
        min_per_slot[rng.randrange(slots)] += 1

    cursor = 0
    for idx, src in enumerate(sources):
        builder.connect_chain(
            src,
            j_split,
            min_per_slot[cursor],
            start_stage=1,
            branch_hint=idx,
            force_types=[ComponentType.PUMP],
        )
        cursor += 1

    # Primary branch
    primary_len = min_per_slot[cursor]
    cursor += 1
    builder.connect_chain(
        j_split,
        j_merge,
        primary_len,
        start_stage=3,
        branch_hint=0,
        role=ConnectionRole.PIPELINE,
        force_types=[ComponentType.PUMP, ComponentType.VALVE],
    )

    # Bypass branch(es)
    for b_idx in range(num_bypasses):
        b_len = min_per_slot[cursor]
        cursor += 1
        builder.connect_chain(
            j_split,
            j_merge,
            b_len,
            start_stage=3,
            branch_hint=b_idx + 1,
            role=ConnectionRole.BYPASS,
            force_types=[ComponentType.VALVE],
        )

    for idx, dst in enumerate(dests):
        builder.connect_chain(
            j_merge,
            dst,
            min_per_slot[cursor],
            start_stage=6,
            branch_hint=idx,
            force_types=[ComponentType.VALVE],
        )
        cursor += 1


def _build_converging(builder: _GraphBuilder, target: int) -> None:
    rng = builder.rng
    p = builder.profile
    num_sources = rng.randint(max(2, p.min_sources), max(2, p.max_sources))
    if target <= 7:
        num_sources = 2
    elif target <= 12:
        num_sources = min(num_sources, 3)

    sources = [
        builder.add_node(ComponentType.SOURCE_TANK, stage=0, branch_hint=i)
        for i in range(num_sources)
    ]

    if target >= 16 and num_sources >= 3:
        j_sub = builder.add_node(ComponentType.JUNCTION, stage=2, branch_hint=0)
        j_main = builder.add_node(ComponentType.JUNCTION, stage=4, branch_hint=0)
        dst = builder.add_node(ComponentType.DESTINATION_TANK, stage=6, branch_hint=0)
        legs = num_sources + 2
        counts = _distribute_budget(max(legs, target - builder.node_count()), legs, rng, min_each=1)
        for i in range(2):
            builder.connect_chain(
                sources[i],
                j_sub,
                counts[i],
                start_stage=1,
                branch_hint=i,
                force_types=[ComponentType.PUMP],
            )
        builder.connect_chain(
            j_sub,
            j_main,
            counts[num_sources],
            start_stage=3,
            branch_hint=0,
            force_types=[ComponentType.VALVE],
        )
        for i in range(2, num_sources):
            builder.connect_chain(
                sources[i],
                j_main,
                counts[i],
                start_stage=1,
                branch_hint=i,
                force_types=[ComponentType.VALVE],
            )
        builder.connect_chain(
            j_main,
            dst,
            counts[num_sources + 1],
            start_stage=5,
            branch_hint=0,
            force_types=[ComponentType.VALVE],
        )
    else:
        j_main = builder.add_node(ComponentType.JUNCTION, stage=2, branch_hint=0)
        dst = builder.add_node(ComponentType.DESTINATION_TANK, stage=4, branch_hint=0)
        legs = num_sources + 1
        min_tail = 0 if target <= 6 else 1
        budget = max(num_sources + min_tail, target - builder.node_count())
        counts = _distribute_budget(budget - min_tail, num_sources, rng, min_each=1)
        for i, src in enumerate(sources):
            builder.connect_chain(
                src,
                j_main,
                counts[i],
                start_stage=1,
                branch_hint=i,
                force_types=[ComponentType.VALVE if i % 2 else ComponentType.PUMP],
            )
        tail_len = max(min_tail, target - builder.node_count())
        builder.connect_chain(
            j_main,
            dst,
            tail_len,
            start_stage=3,
            branch_hint=0,
            force_types=[ComponentType.VALVE],
        )


def _build_multi_stage(builder: _GraphBuilder, target: int) -> None:
    rng = builder.rng
    p = builder.profile
    if target <= 7:
        # Compact 7-node multi-stage branching network
        src = builder.add_node(ComponentType.SOURCE_TANK, stage=0, branch_hint=0)
        j1 = builder.add_node(ComponentType.JUNCTION, stage=1, branch_hint=0)
        j2 = builder.add_node(ComponentType.JUNCTION, stage=3, branch_hint=0)
        d1 = builder.add_node(ComponentType.DESTINATION_TANK, stage=4, branch_hint=0)
        d2 = builder.add_node(ComponentType.DESTINATION_TANK, stage=4, branch_hint=1)
        builder.add_edge(src, j1)
        builder.connect_chain(
            j1, j2, 1, start_stage=2, branch_hint=0, force_types=[ComponentType.PUMP]
        )
        builder.connect_chain(
            j1, d2, 1, start_stage=2, branch_hint=1, force_types=[ComponentType.VALVE]
        )
        builder.connect_chain(
            j2, d1, 1, start_stage=4, branch_hint=0, force_types=[ComponentType.VALVE]
        )
        return

    num_sources = rng.randint(max(1, p.min_sources), min(3, p.max_sources))
    num_dests = rng.randint(max(2, p.min_destinations), min(4, p.max_destinations))
    if target <= 12:
        num_sources = 1
        num_dests = 2
        mid_stages = 2
        nodes_per_stage = 2
    else:
        mid_stages = 2 if target < 20 else 3
        nodes_per_stage = 2 if target < 26 else 3

    sources = [
        builder.add_node(ComponentType.SOURCE_TANK, stage=0, branch_hint=i)
        for i in range(num_sources)
    ]
    stage_junctions: list[list[str]] = []
    for s in range(mid_stages):
        layer = [
            builder.add_node(ComponentType.JUNCTION, stage=(s + 1) * 2, branch_hint=i)
            for i in range(nodes_per_stage)
        ]
        stage_junctions.append(layer)
    dests = [
        builder.add_node(ComponentType.DESTINATION_TANK, stage=(mid_stages + 1) * 2, branch_hint=i)
        for i in range(num_dests)
    ]

    edge_specs: list[tuple[str, str, int, int, ConnectionRole]] = []
    first_count = max(num_sources, len(stage_junctions[0]))
    for i in range(first_count):
        src = sources[i % num_sources]
        tgt = stage_junctions[0][i % len(stage_junctions[0])]
        edge_specs.append((src, tgt, 1, i, ConnectionRole.PIPELINE))

    for s in range(mid_stages - 1):
        curr_layer = stage_junctions[s]
        next_layer = stage_junctions[s + 1]
        for i, u in enumerate(curr_layer):
            v = next_layer[i % len(next_layer)]
            edge_specs.append((u, v, (s + 1) * 2 + 1, i, ConnectionRole.PIPELINE))
        if len(curr_layer) >= 2 and len(next_layer) >= 2:
            use_bypass = p.allow_bypasses and rng.random() < 0.4
            role = ConnectionRole.BYPASS if use_bypass else ConnectionRole.PIPELINE
            edge_specs.append((curr_layer[0], next_layer[1], (s + 1) * 2 + 1, 1, role))

    last_layer = stage_junctions[-1]
    last_count = max(num_dests, len(last_layer))
    for i in range(last_count):
        src_j = last_layer[i % len(last_layer)]
        dst = dests[i % num_dests]
        edge_specs.append((src_j, dst, mid_stages * 2 + 1, i, ConnectionRole.PIPELINE))

    budget = max(0, target - builder.node_count())
    min_each = 1 if budget >= len(edge_specs) else 0
    counts = _distribute_budget(budget, len(edge_specs), rng, min_each=min_each)
    for (u, v, stg, hint, role), count in zip(edge_specs, counts, strict=True):
        builder.connect_chain(
            u,
            v,
            count,
            start_stage=stg,
            branch_hint=hint,
            role=role,
            force_types=[ComponentType.PUMP if stg == 1 else ComponentType.VALVE],
        )


def _build_recirculation(builder: _GraphBuilder, target: int) -> None:
    rng = builder.rng
    num_dests = 2 if target >= 14 else 1
    num_sources = 2 if target >= 22 else 1

    sources = [
        builder.add_node(ComponentType.SOURCE_TANK, stage=0, branch_hint=i)
        for i in range(num_sources)
    ]
    j_early = builder.add_node(ComponentType.JUNCTION, stage=2, branch_hint=0)
    j_late = builder.add_node(ComponentType.JUNCTION, stage=5, branch_hint=0)
    dests = [
        builder.add_node(ComponentType.DESTINATION_TANK, stage=7, branch_hint=i)
        for i in range(num_dests)
    ]

    # Minimum: 1 forward inline, 1 return inline
    if target <= 7:
        builder.add_edge(sources[0], j_early)
        builder.connect_chain(
            j_early,
            j_late,
            1,
            start_stage=3,
            branch_hint=0,
            force_types=[ComponentType.PUMP],
        )
        builder.add_edge(j_late, dests[0])
        # Return loop: 1 or 2 nodes
        ret_len = max(1, target - builder.node_count())
        builder.connect_chain(
            j_late,
            j_early,
            ret_len,
            start_stage=4,
            branch_hint=1,
            role=ConnectionRole.BYPASS,
            is_back_edge=True,
            force_types=[ComponentType.VALVE, ComponentType.CHECK_VALVE],
        )
        return

    num_loops = 2 if target >= 26 else 1
    legs: list[tuple[str, str, int, int, ConnectionRole, bool]] = []
    for i, src in enumerate(sources):
        legs.append((src, j_early, 1, i, ConnectionRole.PIPELINE, False))
    legs.append((j_early, j_late, 3, 0, ConnectionRole.PIPELINE, False))
    for i, dst in enumerate(dests):
        legs.append((j_late, dst, 6, i, ConnectionRole.PIPELINE, False))
    for l_idx in range(num_loops):
        legs.append((j_late, j_early, 4, l_idx + 1, ConnectionRole.BYPASS, True))

    remaining = max(len(legs), target - builder.node_count())
    counts = _distribute_budget(remaining, len(legs), rng, min_each=1)
    for (u, v, stg, hint, role, is_back), count in zip(legs, counts, strict=True):
        forced = (
            [ComponentType.VALVE, ComponentType.CHECK_VALVE]
            if is_back
            else [ComponentType.PUMP if stg <= 3 else ComponentType.VALVE]
        )
        builder.connect_chain(
            u,
            v,
            count,
            start_stage=stg,
            branch_hint=hint,
            role=role,
            is_back_edge=is_back,
            force_types=forced,
        )


def compute_structural_metrics(scene: SceneGraph) -> StructuralMetrics:
    """Compute measurable graph metrics from a SceneGraph."""
    g = nx.DiGraph()
    for comp in scene.components:
        g.add_node(comp.component_id, ctype=comp.component_type)
    for conn in scene.connections:
        g.add_edge(conn.source_id, conn.target_id)

    node_count = g.number_of_nodes()
    edge_count = g.number_of_edges()
    source_count = sum(1 for c in scene.components if c.component_type == ComponentType.SOURCE_TANK)
    dest_count = sum(
        1 for c in scene.components if c.component_type == ComponentType.DESTINATION_TANK
    )
    branch_count = sum(1 for n in g.nodes if g.out_degree(n) > 1)
    bypass_edge_count = sum(1 for c in scene.connections if c.role == ConnectionRole.BYPASS)
    has_cycle = not nx.is_directed_acyclic_graph(g)
    density = round(float(nx.density(g)), 4) if node_count > 1 else 0.0

    return StructuralMetrics(
        node_count=node_count,
        edge_count=edge_count,
        source_count=source_count,
        destination_count=dest_count,
        branch_count=branch_count,
        bypass_edge_count=bypass_edge_count,
        has_cycle=has_cycle,
        graph_density=density,
    )


def compute_canonical_hash(scene: SceneGraph) -> str:
    """Compute a deterministic SHA-256 hash of canonical scene topology, states, and geometry."""
    canonical_payload = {
        "schema_version": scene.schema_version,
        "seed": scene.seed,
        "topology_family": scene.metadata.get("topology_family"),
        "difficulty": scene.metadata.get("difficulty"),
        "theme": scene.metadata.get("theme"),
        "components": [
            {
                "component_id": c.component_id,
                "component_type": c.component_type.value,
                "state": c.state.value,
                "position": {"x": c.position.x, "y": c.position.y},
                "label": c.label,
                "attributes": c.attributes,
            }
            for c in scene.components
        ],
        "connections": [
            {
                "connection_id": e.connection_id,
                "source_id": e.source_id,
                "target_id": e.target_id,
                "direction": e.direction.value,
                "role": e.role.value,
                "state": e.state.value,
                "geometry": [{"x": p.x, "y": p.y} for p in e.geometry],
                "attributes": e.attributes,
            }
            for e in scene.connections
        ],
    }
    encoded = json.dumps(canonical_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def generate_topology(
    *,
    seed: int,
    topology_family: TopologyFamily,
    difficulty: int,
    salt: str = "flowtrace-v1",
) -> tuple[SceneGraph, dict[str, tuple[int, int]], set[str]]:
    """Construct an unpositioned SceneGraph for the requested family and difficulty.

    Returns:
        (scene_graph, node_hints {cid: (stage, branch_hint)}, back_edge_ids)
    """
    profile = get_difficulty_profile(difficulty)
    ctx = SeedContext(base_seed=seed, salt=salt)
    rng = ctx.python_rng("topology", topology_family.value, difficulty)
    target_nodes = rng.randint(profile.min_components, profile.max_components)

    builder = _GraphBuilder(rng=rng, profile=profile)
    builders = {
        TopologyFamily.LINEAR: _build_linear,
        TopologyFamily.PARALLEL_BRANCHING: _build_parallel_branching,
        TopologyFamily.BYPASS: _build_bypass,
        TopologyFamily.CONVERGING: _build_converging,
        TopologyFamily.MULTI_STAGE: _build_multi_stage,
        TopologyFamily.RECIRCULATION: _build_recirculation,
    }
    builders[topology_family](builder, target_nodes)

    components = [
        Component(
            component_id=node.component_id,
            component_type=node.component_type,
            state=node.state,
            position=Point2D(x=0.0, y=0.0),
            label=node.component_id,
            attributes=dict(node.attributes),
        )
        for node in builder.nodes.values()
    ]
    connections = [
        Connection(
            connection_id=edge.connection_id,
            source_id=edge.source_id,
            target_id=edge.target_id,
            role=edge.role,
            state=edge.state,
            attributes={"is_back_edge": edge.is_back_edge} if edge.is_back_edge else {},
        )
        for edge in builder.edges
    ]

    hints = {nid: (node.stage, node.branch_hint) for nid, node in builder.nodes.items()}
    back_edges = {e.connection_id for e in builder.edges if e.is_back_edge}

    draft_scene = SceneGraph(
        scene_id="draft",
        seed=seed,
        components=components,
        connections=connections,
        metadata={
            "topology_family": topology_family.value,
            "difficulty": difficulty,
            "generator_version": __version__,
        },
    )
    return draft_scene, hints, back_edges
