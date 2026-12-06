"""Unit tests for industrial scene graph schemas and flow-permission semantics."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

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


def _sample_scene() -> SceneGraph:
    return SceneGraph(
        scene_id="scene-001",
        seed=42,
        components=[
            Component(
                component_id="src_1",
                component_type=ComponentType.SOURCE_TANK,
                state=ComponentState.ACTIVE,
                position=Point2D(x=10.0, y=50.0),
                label="Feed Tank A",
            ),
            Component(
                component_id="pump_1",
                component_type=ComponentType.PUMP,
                state=ComponentState.ON,
                position=Point2D(x=60.0, y=50.0),
                label="Main Pump",
            ),
            Component(
                component_id="valve_1",
                component_type=ComponentType.VALVE,
                state=ComponentState.OPEN,
                position=Point2D(x=110.0, y=50.0),
                label="Isolation Valve",
            ),
            Component(
                component_id="dst_1",
                component_type=ComponentType.DESTINATION_TANK,
                state=ComponentState.ACTIVE,
                position=Point2D(x=160.0, y=50.0),
                label="Storage Tank B",
            ),
        ],
        connections=[
            Connection(
                connection_id="conn_1",
                source_id="src_1",
                target_id="pump_1",
                geometry=[Point2D(x=10.0, y=50.0), Point2D(x=60.0, y=50.0)],
            ),
            Connection(
                connection_id="conn_2",
                source_id="pump_1",
                target_id="valve_1",
                role=ConnectionRole.PIPELINE,
            ),
            Connection(
                connection_id="conn_3",
                source_id="valve_1",
                target_id="dst_1",
                role=ConnectionRole.BYPASS,
            ),
        ],
        metadata={"generator_mode": "manual_fixture"},
    )


def test_valid_scene_construction_and_flow_semantics() -> None:
    scene = _sample_scene()
    cmap = scene.component_map()

    assert scene.scene_id == "scene-001"
    assert len(cmap) == 4
    assert cmap["src_1"].permits_flow() is True
    assert cmap["pump_1"].permits_flow() is True
    assert cmap["valve_1"].permits_flow() is True
    assert scene.connections[0].permits_flow(cmap["src_1"], cmap["pump_1"]) is True

    closed_valve = cmap["valve_1"].model_copy(update={"state": ComponentState.CLOSED})
    assert closed_valve.permits_flow() is False
    assert scene.connections[2].permits_flow(closed_valve, cmap["dst_1"]) is False

    blocked_conn = scene.connections[0].model_copy(update={"state": ConnectionState.BLOCKED})
    assert blocked_conn.permits_flow(cmap["src_1"], cmap["pump_1"]) is False


def test_duplicate_component_id_rejected() -> None:
    with pytest.raises(ValidationError, match="Duplicate component_id"):
        SceneGraph(
            scene_id="dup-comp",
            seed=1,
            components=[
                Component(
                    component_id="n1",
                    component_type=ComponentType.SOURCE_TANK,
                    state=ComponentState.ACTIVE,
                    position=Point2D(x=0.0, y=0.0),
                ),
                Component(
                    component_id="n1",
                    component_type=ComponentType.VALVE,
                    state=ComponentState.OPEN,
                    position=Point2D(x=10.0, y=0.0),
                ),
            ],
        )


def test_duplicate_connection_id_and_self_loop_rejected() -> None:
    comps = [
        Component(
            component_id="a",
            component_type=ComponentType.SOURCE_TANK,
            state=ComponentState.ACTIVE,
            position=Point2D(x=0.0, y=0.0),
        ),
        Component(
            component_id="b",
            component_type=ComponentType.DESTINATION_TANK,
            state=ComponentState.ACTIVE,
            position=Point2D(x=20.0, y=0.0),
        ),
    ]

    with pytest.raises(ValidationError, match="cannot connect component"):
        Connection(connection_id="c1", source_id="a", target_id="a")

    with pytest.raises(ValidationError, match="Duplicate connection_id"):
        SceneGraph(
            scene_id="dup-conn",
            seed=1,
            components=comps,
            connections=[
                Connection(connection_id="c1", source_id="a", target_id="b"),
                Connection(connection_id="c1", source_id="b", target_id="a"),
            ],
        )


def test_invalid_connection_endpoint_rejected() -> None:
    base_components = _sample_scene().components

    with pytest.raises(ValidationError, match="unknown source_id"):
        SceneGraph(
            scene_id="bad-src",
            seed=1,
            components=base_components,
            connections=[
                Connection(connection_id="c_bad", source_id="missing", target_id="dst_1")
            ],
        )

    with pytest.raises(ValidationError, match="unknown target_id"):
        SceneGraph(
            scene_id="bad-dst",
            seed=1,
            components=base_components,
            connections=[
                Connection(connection_id="c_bad", source_id="src_1", target_id="missing")
            ],
        )


@pytest.mark.parametrize(
    ("component_type", "invalid_state"),
    [
        (ComponentType.PUMP, ComponentState.OPEN),
        (ComponentType.VALVE, ComponentState.ON),
        (ComponentType.SOURCE_TANK, ComponentState.CLOSED),
        (ComponentType.CHECK_VALVE, ComponentState.OPEN),
        (ComponentType.JUNCTION, ComponentState.OFF),
    ],
)
def test_invalid_component_state_rejected(
    component_type: ComponentType, invalid_state: ComponentState
) -> None:
    with pytest.raises(ValidationError, match="Invalid state"):
        Component(
            component_id="bad_comp",
            component_type=component_type,
            state=invalid_state,
            position=Point2D(x=0.0, y=0.0),
        )


def test_scene_json_roundtrip() -> None:
    original = _sample_scene()
    serialized = original.to_json()
    restored = SceneGraph.from_json(serialized)

    assert restored == original
    assert restored.model_dump() == original.model_dump()
