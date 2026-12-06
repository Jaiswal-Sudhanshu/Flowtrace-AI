"""Immutable semantic and appearance intervention operators for counterfactual twins."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from flowtrace.generator.topology import compute_canonical_hash
from flowtrace.renderer.themes import RenderStyleOptions
from flowtrace.schemas.counterfactual import InterventionOperator
from flowtrace.schemas.generation import VisualTheme
from flowtrace.schemas.scene import (
    ComponentState,
    ComponentType,
    ConnectionRole,
    SceneGraph,
)


class InterventionError(ValueError):
    """Raised when an intervention operator cannot be applied cleanly to a scene."""


@dataclass(frozen=True, slots=True)
class SemanticInterventionResult:
    """Output of applying a single semantic state or direction intervention."""

    twin_scene: SceneGraph
    operator: InterventionOperator
    target_id: str
    original_value: Any
    modified_value: Any


@dataclass(frozen=True, slots=True)
class AppearanceInterventionResult:
    """Output of applying a layout-invariant appearance-only transformation."""

    twin_scene: SceneGraph
    operator: InterventionOperator
    original_value: Any
    modified_value: Any
    theme: VisualTheme
    style_options: RenderStyleOptions
    appearance_params: dict[str, Any]


def _finalize_twin_scene(scene: SceneGraph) -> SceneGraph:
    """Recompute deterministic `canonical_hash` and `scene_id` on a modified copy."""
    meta = dict(scene.metadata)
    pre_hash = scene.model_copy(update={"metadata": meta})
    canonical_hash = compute_canonical_hash(pre_hash)
    meta["canonical_hash"] = canonical_hash
    return pre_hash.model_copy(
        update={"scene_id": f"scene_{canonical_hash[:12]}", "metadata": meta}
    )


def apply_valve_state_intervention(
    scene: SceneGraph,
    valve_id: str,
    *,
    operator: InterventionOperator = InterventionOperator.VALVE_STATE,
) -> SemanticInterventionResult:
    """Return a deep copy of `scene` with isolation valve `valve_id` toggled OPEN<->CLOSED."""
    cmap = scene.component_map()
    if valve_id not in cmap:
        raise InterventionError(f"Valve {valve_id!r} not found in scene {scene.scene_id}.")
    comp = cmap[valve_id]
    if comp.component_type != ComponentType.VALVE:
        raise InterventionError(
            f"Component {valve_id!r} is {comp.component_type.value}, not valve."
        )
    if comp.state == ComponentState.OPEN:
        new_state = ComponentState.CLOSED
    elif comp.state == ComponentState.CLOSED:
        new_state = ComponentState.OPEN
    else:
        raise InterventionError(
            f"Valve {valve_id!r} has state {comp.state.value!r}; only open/closed can toggle."
        )

    cloned = scene.model_copy(deep=True)
    updated_comps = [
        c.model_copy(update={"state": new_state}) if c.component_id == valve_id else c
        for c in cloned.components
    ]
    twin = _finalize_twin_scene(cloned.model_copy(update={"components": updated_comps}))
    return SemanticInterventionResult(
        twin_scene=twin,
        operator=operator,
        target_id=valve_id,
        original_value=comp.state.value,
        modified_value=new_state.value,
    )


def apply_pump_state_intervention(
    scene: SceneGraph,
    pump_id: str,
) -> SemanticInterventionResult:
    """Return a deep copy of `scene` with pump `pump_id` toggled ON<->OFF."""
    cmap = scene.component_map()
    if pump_id not in cmap:
        raise InterventionError(f"Pump {pump_id!r} not found in scene {scene.scene_id}.")
    comp = cmap[pump_id]
    if comp.component_type != ComponentType.PUMP:
        raise InterventionError(f"Component {pump_id!r} is {comp.component_type.value}, not pump.")
    if comp.state == ComponentState.ON:
        new_state = ComponentState.OFF
    elif comp.state == ComponentState.OFF:
        new_state = ComponentState.ON
    else:
        raise InterventionError(
            f"Pump {pump_id!r} has state {comp.state.value!r}; only on/off can toggle."
        )

    cloned = scene.model_copy(deep=True)
    updated_comps = [
        c.model_copy(update={"state": new_state}) if c.component_id == pump_id else c
        for c in cloned.components
    ]
    twin = _finalize_twin_scene(cloned.model_copy(update={"components": updated_comps}))
    return SemanticInterventionResult(
        twin_scene=twin,
        operator=InterventionOperator.PUMP_STATE,
        target_id=pump_id,
        original_value=comp.state.value,
        modified_value=new_state.value,
    )


def find_bypass_valve_ids(scene: SceneGraph) -> list[str]:
    """Identify isolation valves situated on a ConnectionRole.BYPASS branch."""
    bypass_nodes: set[str] = set()
    for conn in scene.connections:
        if conn.role == ConnectionRole.BYPASS:
            bypass_nodes.add(conn.source_id)
            bypass_nodes.add(conn.target_id)
    return sorted(
        c.component_id
        for c in scene.components
        if c.component_type == ComponentType.VALVE
        and c.component_id in bypass_nodes
        and c.state in (ComponentState.OPEN, ComponentState.CLOSED)
    )


def apply_bypass_availability_intervention(
    scene: SceneGraph,
    valve_id: str,
) -> SemanticInterventionResult:
    """Toggle a bypass-branch isolation valve OPEN<->CLOSED."""
    if valve_id not in find_bypass_valve_ids(scene):
        raise InterventionError(f"Valve {valve_id!r} is not an eligible toggleable bypass valve.")
    return apply_valve_state_intervention(
        scene,
        valve_id,
        operator=InterventionOperator.BYPASS_AVAILABILITY,
    )


def find_reversible_connection_ids(scene: SceneGraph) -> list[str]:
    """Return connections whose endpoints have non-directional glyphs for clean reversal."""
    cmap = scene.component_map()
    non_directional = {
        ComponentType.SOURCE_TANK,
        ComponentType.DESTINATION_TANK,
        ComponentType.VALVE,
        ComponentType.JUNCTION,
        ComponentType.FILTER,
    }
    eligible: list[str] = []
    for conn in scene.connections:
        if len(conn.geometry) < 2:
            continue
        src_t = cmap[conn.source_id].component_type
        dst_t = cmap[conn.target_id].component_type
        if src_t in non_directional and dst_t in non_directional:
            eligible.append(conn.connection_id)
    return sorted(eligible)


def apply_direction_reversal_intervention(
    scene: SceneGraph,
    connection_id: str,
) -> SemanticInterventionResult:
    """Reverse directed connection `connection_id` and its polyline geometry."""
    target_conn = next(
        (c for c in scene.connections if c.connection_id == connection_id),
        None,
    )
    if target_conn is None:
        raise InterventionError(f"Connection {connection_id!r} not found.")
    if connection_id not in find_reversible_connection_ids(scene):
        raise InterventionError(
            f"Connection {connection_id!r} cannot be reversed cleanly without glyph ambiguity."
        )

    cloned = scene.model_copy(deep=True)
    updated_conns = []
    for conn in cloned.connections:
        if conn.connection_id == connection_id:
            updated_conns.append(
                conn.model_copy(
                    update={
                        "source_id": conn.target_id,
                        "target_id": conn.source_id,
                        "geometry": list(reversed(conn.geometry)),
                    }
                )
            )
        else:
            updated_conns.append(conn)

    twin = _finalize_twin_scene(cloned.model_copy(update={"connections": updated_conns}))
    return SemanticInterventionResult(
        twin_scene=twin,
        operator=InterventionOperator.DIRECTION_REVERSAL,
        target_id=connection_id,
        original_value=f"{target_conn.source_id}->{target_conn.target_id}",
        modified_value=f"{target_conn.target_id}->{target_conn.source_id}",
    )


def apply_appearance_intervention(
    scene: SceneGraph,
    operator: InterventionOperator,
    *,
    original_theme: VisualTheme = VisualTheme.ENGINEERING,
) -> AppearanceInterventionResult:
    """Apply an answer-preserving visual transformation while keeping SceneGraph unchanged."""
    cloned = scene.model_copy(deep=True)

    if operator == InterventionOperator.THEME_MONOCHROME:
        if original_theme == VisualTheme.MONOCHROME:
            raise InterventionError("Scene is already rendered in monochrome theme.")
        target_theme = VisualTheme.MONOCHROME
        style = RenderStyleOptions()
        orig_val = original_theme.value
        mod_val = target_theme.value
        params = {"theme": target_theme.value}
    elif operator == InterventionOperator.THEME_BLUEPRINT:
        if original_theme == VisualTheme.BLUEPRINT:
            raise InterventionError("Scene is already rendered in blueprint theme.")
        target_theme = VisualTheme.BLUEPRINT
        style = RenderStyleOptions()
        orig_val = original_theme.value
        mod_val = target_theme.value
        params = {"theme": target_theme.value}
    elif operator == InterventionOperator.STROKE_WEIGHT:
        target_theme = original_theme
        style = RenderStyleOptions(pipe_stroke_width=3.8, grid_opacity=0.25)
        orig_val = "pipe_stroke_width=2.6"
        mod_val = "pipe_stroke_width=3.8"
        params = {"pipe_stroke_width": 3.8, "grid_opacity": 0.25}
    elif operator == InterventionOperator.FONT_SCALE:
        target_theme = original_theme
        style = RenderStyleOptions(font_size=11.6)
        orig_val = "font_size=10.5"
        mod_val = "font_size=11.6"
        params = {"font_size": 11.6}
    else:
        raise InterventionError(f"Operator {operator.value!r} is not an appearance operator.")

    return AppearanceInterventionResult(
        twin_scene=cloned,
        operator=operator,
        original_value=orig_val,
        modified_value=mod_val,
        theme=target_theme,
        style_options=style,
        appearance_params=params,
    )
