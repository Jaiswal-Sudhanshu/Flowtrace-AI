"""Deterministic primary (NetworkX) and secondary (native Python) reasoning solvers."""

from flowtrace.reasoning.primary_solver import (
    NetworkXSolver,
    build_operational_graph,
    build_physical_graph,
    count_components,
    count_simple_routes_bounded,
    critical_components,
    direct_connections,
    downstream_components,
    get_component_state,
    has_alternative_simple_routes,
    has_directed_cycle,
    is_reachable,
    reachable_destinations,
    shortest_hop_count,
    unique_shortest_path,
    upstream_components,
    upstream_sources,
)
from flowtrace.reasoning.secondary_solver import NativePythonSolver

__all__ = [
    "NativePythonSolver",
    "NetworkXSolver",
    "build_operational_graph",
    "build_physical_graph",
    "count_components",
    "count_simple_routes_bounded",
    "critical_components",
    "direct_connections",
    "downstream_components",
    "get_component_state",
    "has_alternative_simple_routes",
    "has_directed_cycle",
    "is_reachable",
    "reachable_destinations",
    "shortest_hop_count",
    "unique_shortest_path",
    "upstream_components",
    "upstream_sources",
]
