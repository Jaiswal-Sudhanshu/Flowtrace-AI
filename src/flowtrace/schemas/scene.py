"""Structured industrial scene graph schemas and simplified flow semantics.

FlowTrace models simplified industrial connectivity rather than physical hydraulic,
pressure, or fluid dynamics simulation.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ComponentType(StrEnum):
    """Supported industrial component types in a FlowTrace scene."""

    SOURCE_TANK = "source_tank"
    DESTINATION_TANK = "destination_tank"
    PUMP = "pump"
    VALVE = "valve"
    CHECK_VALVE = "check_valve"
    JUNCTION = "junction"
    FILTER = "filter"


class ComponentState(StrEnum):
    """Operating states for industrial components."""

    ACTIVE = "active"
    EMPTY = "empty"
    FULL = "full"
    ISOLATED = "isolated"
    ON = "on"
    OFF = "off"
    OPEN = "open"
    CLOSED = "closed"
    BLOCKED = "blocked"
    FAULT = "fault"


ALLOWED_STATES_BY_COMPONENT: dict[ComponentType, frozenset[ComponentState]] = {
    ComponentType.SOURCE_TANK: frozenset(
        {ComponentState.ACTIVE, ComponentState.EMPTY, ComponentState.ISOLATED}
    ),
    ComponentType.DESTINATION_TANK: frozenset(
        {ComponentState.ACTIVE, ComponentState.FULL, ComponentState.ISOLATED}
    ),
    ComponentType.PUMP: frozenset(
        {ComponentState.ON, ComponentState.OFF, ComponentState.FAULT}
    ),
    ComponentType.VALVE: frozenset(
        {ComponentState.OPEN, ComponentState.CLOSED, ComponentState.FAULT}
    ),
    ComponentType.CHECK_VALVE: frozenset(
        {ComponentState.ACTIVE, ComponentState.BLOCKED}
    ),
    ComponentType.JUNCTION: frozenset(
        {ComponentState.ACTIVE, ComponentState.BLOCKED}
    ),
    ComponentType.FILTER: frozenset(
        {ComponentState.ACTIVE, ComponentState.BLOCKED}
    ),
}

FLOW_PERMITTING_STATES: dict[ComponentType, frozenset[ComponentState]] = {
    ComponentType.SOURCE_TANK: frozenset({ComponentState.ACTIVE}),
    ComponentType.DESTINATION_TANK: frozenset({ComponentState.ACTIVE}),
    ComponentType.PUMP: frozenset({ComponentState.ON}),
    ComponentType.VALVE: frozenset({ComponentState.OPEN}),
    ComponentType.CHECK_VALVE: frozenset({ComponentState.ACTIVE}),
    ComponentType.JUNCTION: frozenset({ComponentState.ACTIVE}),
    ComponentType.FILTER: frozenset({ComponentState.ACTIVE}),
}


class ConnectionRole(StrEnum):
    """Functional role of a directed pipeline connection."""

    PIPELINE = "pipeline"
    BYPASS = "bypass"


class ConnectionDirection(StrEnum):
    """Directionality of a connection edge."""

    DIRECTED = "directed"


class ConnectionState(StrEnum):
    """Flow state of a pipeline connection."""

    OPEN = "open"
    BLOCKED = "blocked"


class Point2D(BaseModel):
    """2D visual coordinate in diagram canvas space."""

    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0.0)
    y: float = Field(ge=0.0)


class Component(BaseModel):
    """Node in the industrial scene graph."""

    model_config = ConfigDict(extra="forbid")

    component_id: str = Field(min_length=1)
    component_type: ComponentType
    state: ComponentState
    position: Point2D
    label: str = Field(default="")
    attributes: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_state_for_type(self) -> Component:
        allowed = ALLOWED_STATES_BY_COMPONENT[self.component_type]
        if self.state not in allowed:
            allowed_values = sorted(s.value for s in allowed)
            raise ValueError(
                f"Invalid state {self.state.value!r} for component type "
                f"{self.component_type.value!r}. Allowed states: {allowed_values}."
            )
        return self

    def permits_flow(self) -> bool:
        """Return True iff this component's operating state permits flow."""
        return self.state in FLOW_PERMITTING_STATES[self.component_type]


class Connection(BaseModel):
    """Directed pipeline or bypass edge between two industrial components."""

    model_config = ConfigDict(extra="forbid")

    connection_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    target_id: str = Field(min_length=1)
    direction: ConnectionDirection = ConnectionDirection.DIRECTED
    role: ConnectionRole = ConnectionRole.PIPELINE
    state: ConnectionState = ConnectionState.OPEN
    geometry: list[Point2D] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_non_self_loop(self) -> Connection:
        if self.source_id == self.target_id:
            raise ValueError(
                f"Connection {self.connection_id!r} cannot connect component "
                f"{self.source_id!r} to itself."
            )
        return self

    def permits_flow(self, source: Component, target: Component) -> bool:
        """Return True iff this connection and both endpoints permit forward flow."""
        return (
            self.state == ConnectionState.OPEN
            and source.permits_flow()
            and target.permits_flow()
        )


class SceneGraph(BaseModel):
    """Serializable structured directed graph representing an industrial scene."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0", min_length=1)
    scene_id: str = Field(min_length=1)
    seed: int = Field(ge=0)
    components: list[Component] = Field(min_length=1)
    connections: list[Connection] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_graph_integrity(self) -> SceneGraph:
        component_ids: set[str] = set()
        for comp in self.components:
            if comp.component_id in component_ids:
                raise ValueError(
                    f"Duplicate component_id detected: {comp.component_id!r}."
                )
            component_ids.add(comp.component_id)

        connection_ids: set[str] = set()
        for conn in self.connections:
            if conn.connection_id in connection_ids:
                raise ValueError(
                    f"Duplicate connection_id detected: {conn.connection_id!r}."
                )
            connection_ids.add(conn.connection_id)

            if conn.source_id not in component_ids:
                raise ValueError(
                    f"Connection {conn.connection_id!r} references unknown "
                    f"source_id {conn.source_id!r}."
                )
            if conn.target_id not in component_ids:
                raise ValueError(
                    f"Connection {conn.connection_id!r} references unknown "
                    f"target_id {conn.target_id!r}."
                )

        return self

    def component_map(self) -> dict[str, Component]:
        """Return a lookup dictionary mapping component_id to Component."""
        return {comp.component_id: comp for comp in self.components}

    def to_json(self, *, indent: int | None = 2) -> str:
        """Serialize the scene graph to JSON."""
        return self.model_dump_json(indent=indent)

    @classmethod
    def from_json(cls, payload: str) -> SceneGraph:
        """Deserialize and validate a SceneGraph from a JSON string."""
        return cls.model_validate_json(payload)
