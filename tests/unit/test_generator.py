"""Unit tests for procedural topology generation, difficulty levels, and reproducibility."""

from __future__ import annotations

import pytest

from flowtrace.generator.difficulty import get_difficulty_profile
from flowtrace.generator.pipeline import generate_validated_scene
from flowtrace.schemas.generation import TopologyFamily, VisualTheme
from flowtrace.schemas.scene import ComponentState, ComponentType, ConnectionRole, Point2D


def test_same_seed_reproducibility() -> None:
    b1 = generate_validated_scene(
        seed=42,
        topology_family=TopologyFamily.BYPASS,
        difficulty=3,
        theme=VisualTheme.ENGINEERING,
    )
    b2 = generate_validated_scene(
        seed=42,
        topology_family=TopologyFamily.BYPASS,
        difficulty=3,
        theme=VisualTheme.ENGINEERING,
    )

    assert b1.scene.scene_id == b2.scene.scene_id
    assert b1.scene.to_json() == b2.scene.to_json()
    assert b1.svg_text == b2.svg_text
    assert b1.validation.passed is True


def test_different_seeds_produce_structural_diversity() -> None:
    signatures = set()
    for seed in range(100, 112):
        bundle = generate_validated_scene(
            seed=seed,
            topology_family=TopologyFamily.MULTI_STAGE,
            difficulty=3,
        )
        sig = (
            len(bundle.scene.components),
            len(bundle.scene.connections),
            tuple((c.component_type.value, c.state.value) for c in bundle.scene.components),
        )
        signatures.add(sig)

    assert len(signatures) >= 4


@pytest.mark.parametrize("family", list(TopologyFamily))
def test_all_topology_families_generate_and_validate(family: TopologyFamily) -> None:
    bundle = generate_validated_scene(
        seed=2026,
        topology_family=family,
        difficulty=3,
    )
    assert bundle.validation.passed is True, bundle.validation.errors
    metrics = bundle.structural_metrics
    assert metrics.node_count >= 4
    assert metrics.edge_count >= 3
    assert metrics.source_count >= 1
    assert metrics.destination_count >= 1

    if family == TopologyFamily.RECIRCULATION:
        assert metrics.has_cycle is True
    elif family == TopologyFamily.BYPASS:
        assert metrics.bypass_edge_count >= 1
        assert metrics.has_cycle is False
    elif family == TopologyFamily.PARALLEL_BRANCHING:
        assert metrics.destination_count >= 2
        assert metrics.branch_count >= 1
    elif family == TopologyFamily.CONVERGING:
        assert metrics.source_count >= 2
    elif family == TopologyFamily.LINEAR:
        assert metrics.source_count == 1
        assert metrics.destination_count == 1
        assert metrics.has_cycle is False


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_all_difficulty_levels_respect_structural_ranges(level: int) -> None:
    profile = get_difficulty_profile(level)
    family = TopologyFamily.MULTI_STAGE if level >= 2 else TopologyFamily.LINEAR
    bundle = generate_validated_scene(
        seed=500 + level,
        topology_family=family,
        difficulty=level,
    )
    assert bundle.validation.passed is True, bundle.validation.errors
    node_count = bundle.structural_metrics.node_count
    assert profile.min_components <= node_count <= profile.max_components + 2


def test_all_component_types_and_non_flow_states_keep_physical_edges() -> None:
    # Generate across a few seeds at level 3 multi_stage to observe all 7 component types
    observed_types: set[ComponentType] = set()
    observed_closed_or_off = False
    for s in range(1, 20):
        bundle = generate_validated_scene(
            seed=s * 17,
            topology_family=TopologyFamily.RECIRCULATION,
            difficulty=3,
        )
        cmap = bundle.scene.component_map()
        for comp in bundle.scene.components:
            observed_types.add(comp.component_type)
            if comp.state in (ComponentState.CLOSED, ComponentState.OFF):
                observed_closed_or_off = True
                # Verify physical connections still exist in scene graph
                attached = [
                    e
                    for e in bundle.scene.connections
                    if e.source_id == comp.component_id or e.target_id == comp.component_id
                ]
                assert len(attached) >= 2
                assert comp.permits_flow() is False
                assert cmap[comp.component_id].state == comp.state

    assert observed_types == set(ComponentType)
    assert observed_closed_or_off is True


def test_scene_point_and_bypass_role_present() -> None:
    bundle = generate_validated_scene(
        seed=77,
        topology_family=TopologyFamily.BYPASS,
        difficulty=2,
    )
    assert all(isinstance(c.position, Point2D) for c in bundle.scene.components)
    assert any(e.role == ConnectionRole.BYPASS for e in bundle.scene.connections)
