"""Hand-authored small industrial SceneGraph fixtures with known expected answers."""

from __future__ import annotations

from flowtrace.schemas.scene import (
    Component,
    ComponentState,
    ComponentType,
    Connection,
    ConnectionRole,
    Point2D,
    SceneGraph,
)


def _c(
    cid: str,
    ctype: ComponentType,
    state: ComponentState,
    x: float,
    y: float = 100.0,
) -> Component:
    return Component(
        component_id=cid,
        component_type=ctype,
        state=state,
        position=Point2D(x=x, y=y),
        label=cid,
    )


def _e(
    eid: str,
    src: str,
    dst: str,
    role: ConnectionRole = ConnectionRole.PIPELINE,
) -> Connection:
    return Connection(
        connection_id=eid,
        source_id=src,
        target_id=dst,
        role=role,
        geometry=[Point2D(x=0.0, y=100.0), Point2D(x=100.0, y=100.0)],
    )


def make_open_linear_chain() -> SceneGraph:
    """T01 -> P01(ON) -> V01(OPEN) -> T02."""
    return SceneGraph(
        scene_id="fix_open_linear",
        seed=1,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50),
            _c("P01", ComponentType.PUMP, ComponentState.ON, 150),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 250),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 350),
        ],
        connections=[
            _e("E01", "T01", "P01"),
            _e("E02", "P01", "V01"),
            _e("E03", "V01", "T02"),
        ],
    )


def make_closed_valve_chain() -> SceneGraph:
    """T01 -> P01(ON) -> V01(CLOSED) -> T02."""
    return SceneGraph(
        scene_id="fix_closed_valve",
        seed=2,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50),
            _c("P01", ComponentType.PUMP, ComponentState.ON, 150),
            _c("V01", ComponentType.VALVE, ComponentState.CLOSED, 250),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 350),
        ],
        connections=[
            _e("E01", "T01", "P01"),
            _e("E02", "P01", "V01"),
            _e("E03", "V01", "T02"),
        ],
    )


def make_inactive_pump_chain() -> SceneGraph:
    """T01 -> P01(OFF) -> V01(OPEN) -> T02."""
    return SceneGraph(
        scene_id="fix_inactive_pump",
        seed=3,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50),
            _c("P01", ComponentType.PUMP, ComponentState.OFF, 150),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 250),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 350),
        ],
        connections=[
            _e("E01", "T01", "P01"),
            _e("E02", "P01", "V01"),
            _e("E03", "V01", "T02"),
        ],
    )


def make_parallel_branches() -> SceneGraph:
    """T01 -> J01 -> (V01(OPEN) -> T02, V02(CLOSED) -> T03)."""
    return SceneGraph(
        scene_id="fix_parallel",
        seed=4,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 150),
            _c("J01", ComponentType.JUNCTION, ComponentState.ACTIVE, 150, 150),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 250, 80),
            _c("V02", ComponentType.VALVE, ComponentState.CLOSED, 250, 220),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 350, 80),
            _c("T03", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 350, 220),
        ],
        connections=[
            _e("E01", "T01", "J01"),
            _e("E02", "J01", "V01"),
            _e("E03", "V01", "T02"),
            _e("E04", "J01", "V02"),
            _e("E05", "V02", "T03"),
        ],
    )


def make_bypass_route(*, bypass_open: bool = True) -> SceneGraph:
    """T01 -> J01 -> (P01(ON) -> V01(OPEN) -> J02, bypass: V02 -> J02) -> T02."""
    return SceneGraph(
        scene_id=f"fix_bypass_{'open' if bypass_open else 'closed'}",
        seed=5,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 100),
            _c("J01", ComponentType.JUNCTION, ComponentState.ACTIVE, 150, 100),
            _c("P01", ComponentType.PUMP, ComponentState.ON, 250, 100),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 350, 100),
            _c(
                "V02",
                ComponentType.VALVE,
                ComponentState.OPEN if bypass_open else ComponentState.CLOSED,
                300,
                220,
            ),
            _c("J02", ComponentType.JUNCTION, ComponentState.ACTIVE, 450, 100),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 550, 100),
        ],
        connections=[
            _e("E01", "T01", "J01"),
            _e("E02", "J01", "P01"),
            _e("E03", "P01", "V01"),
            _e("E04", "V01", "J02"),
            _e("E05", "J01", "V02", ConnectionRole.BYPASS),
            _e("E06", "V02", "J02", ConnectionRole.BYPASS),
            _e("E07", "J02", "T02"),
        ],
    )


def make_multi_source_multi_dest() -> SceneGraph:
    """T01->V01(OPEN)->J01, T02->V02(CLOSED)->J01, J01->(P01(ON)->T03, P02(OFF)->T04)."""
    return SceneGraph(
        scene_id="fix_multi_src_dst",
        seed=6,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 80),
            _c("T02", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 220),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 150, 80),
            _c("V02", ComponentType.VALVE, ComponentState.CLOSED, 150, 220),
            _c("J01", ComponentType.JUNCTION, ComponentState.ACTIVE, 250, 150),
            _c("P01", ComponentType.PUMP, ComponentState.ON, 350, 80),
            _c("P02", ComponentType.PUMP, ComponentState.OFF, 350, 220),
            _c("T03", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 450, 80),
            _c("T04", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 450, 220),
        ],
        connections=[
            _e("E01", "T01", "V01"),
            _e("E02", "V01", "J01"),
            _e("E03", "T02", "V02"),
            _e("E04", "V02", "J01"),
            _e("E05", "J01", "P01"),
            _e("E06", "P01", "T03"),
            _e("E07", "J01", "P02"),
            _e("E08", "P02", "T04"),
        ],
    )


def make_disconnected_scene() -> SceneGraph:
    """T01 -> V01(OPEN) -> T02, plus disconnected T03 -> T04."""
    return SceneGraph(
        scene_id="fix_disconnected",
        seed=7,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 80),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 150, 80),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 250, 80),
            _c("T03", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 220),
            _c("T04", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 250, 220),
        ],
        connections=[
            _e("E01", "T01", "V01"),
            _e("E02", "V01", "T02"),
            _e("E03", "T03", "T04"),
        ],
    )


def make_directed_cycle_scene(*, return_open: bool = True) -> SceneGraph:
    """T01 -> J01 -> P01(ON) -> J02 -> T02, with return J02 -> CV01(ACTIVE/BLOCKED) -> J01."""
    return SceneGraph(
        scene_id="fix_cycle",
        seed=8,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 100),
            _c("J01", ComponentType.JUNCTION, ComponentState.ACTIVE, 150, 100),
            _c("P01", ComponentType.PUMP, ComponentState.ON, 250, 100),
            _c("J02", ComponentType.JUNCTION, ComponentState.ACTIVE, 350, 100),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 450, 100),
            _c(
                "CV01",
                ComponentType.CHECK_VALVE,
                ComponentState.ACTIVE if return_open else ComponentState.BLOCKED,
                250,
                220,
            ),
        ],
        connections=[
            _e("E01", "T01", "J01"),
            _e("E02", "J01", "P01"),
            _e("E03", "P01", "J02"),
            _e("E04", "J02", "T02"),
            _e("E05", "J02", "CV01", ConnectionRole.BYPASS),
            _e("E06", "CV01", "J01", ConnectionRole.BYPASS),
        ],
    )


def make_reverse_direction_scene() -> SceneGraph:
    """T01 -> V01(OPEN) <- T02 (middle edge points backward from T02 into V01!)."""
    return SceneGraph(
        scene_id="fix_reverse",
        seed=9,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 150),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 250),
        ],
        connections=[
            _e("E01", "T01", "V01"),
            _e("E02", "T02", "V01"),
        ],
    )


def make_diamond_equal_shortest_paths() -> SceneGraph:
    """T01 -> J01 -> (V01(OPEN), V02(OPEN)) -> J02 -> T02 (two 4-hop shortest paths)."""
    return SceneGraph(
        scene_id="fix_equal_diamond",
        seed=10,
        components=[
            _c("T01", ComponentType.SOURCE_TANK, ComponentState.ACTIVE, 50, 150),
            _c("J01", ComponentType.JUNCTION, ComponentState.ACTIVE, 150, 150),
            _c("V01", ComponentType.VALVE, ComponentState.OPEN, 250, 80),
            _c("V02", ComponentType.VALVE, ComponentState.OPEN, 250, 220),
            _c("J02", ComponentType.JUNCTION, ComponentState.ACTIVE, 350, 150),
            _c("T02", ComponentType.DESTINATION_TANK, ComponentState.ACTIVE, 450, 150),
        ],
        connections=[
            _e("E01", "T01", "J01"),
            _e("E02", "J01", "V01"),
            _e("E03", "V01", "J02"),
            _e("E04", "J01", "V02"),
            _e("E05", "V02", "J02"),
            _e("E06", "J02", "T02"),
        ],
    )
