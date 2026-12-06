"""Typed schemas for Phase 02 scene generation, validation, and dataset manifests."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TopologyFamily(StrEnum):
    """Supported procedural industrial topology families."""

    LINEAR = "linear"
    PARALLEL_BRANCHING = "parallel_branching"
    BYPASS = "bypass"
    CONVERGING = "converging"
    MULTI_STAGE = "multi_stage"
    RECIRCULATION = "recirculation"


class VisualTheme(StrEnum):
    """Supported deterministic SVG/PNG visual themes."""

    ENGINEERING = "engineering"
    MONOCHROME = "monochrome"
    BLUEPRINT = "blueprint"


class StructuralMetrics(BaseModel):
    """Measurable structural complexity metrics for a generated SceneGraph."""

    model_config = ConfigDict(extra="forbid")

    node_count: int = Field(ge=1)
    edge_count: int = Field(ge=0)
    source_count: int = Field(ge=0)
    destination_count: int = Field(ge=0)
    branch_count: int = Field(ge=0)
    bypass_edge_count: int = Field(ge=0)
    has_cycle: bool
    graph_density: float = Field(ge=0.0)


class ValidationCheckRecord(BaseModel):
    """Result of an individual automated scene validation check."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    passed: bool
    detail: str = ""


class SceneValidationResult(BaseModel):
    """Full validation report written to `validation.json` per scene."""

    model_config = ConfigDict(extra="forbid")

    scene_id: str = Field(min_length=1)
    passed: bool
    checks: list[ValidationCheckRecord] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    svg_component_count: int = Field(ge=0)
    svg_connection_count: int = Field(ge=0)
    png_width: int = Field(ge=0)
    png_height: int = Field(ge=0)


class SceneArtifactEntry(BaseModel):
    """Manifest entry for a single accepted scene."""

    model_config = ConfigDict(extra="forbid")

    scene_id: str = Field(min_length=1)
    seed: int = Field(ge=0)
    topology_family: TopologyFamily
    difficulty: int = Field(ge=1, le=5)
    theme: VisualTheme
    structural_metrics: StructuralMetrics
    relative_paths: dict[str, str]
    checksums: dict[str, str]


class DatasetSummaryMetrics(BaseModel):
    """Aggregate generation statistics recorded in `manifest.json`."""

    model_config = ConfigDict(extra="forbid")

    requested_count: int = Field(ge=1)
    accepted_count: int = Field(ge=0)
    rejected_attempts: int = Field(ge=0)
    duration_seconds: float = Field(ge=0.0)
    avg_components: float = Field(ge=0.0)
    avg_edges: float = Field(ge=0.0)
    topology_distribution: dict[str, int] = Field(default_factory=dict)
    difficulty_distribution: dict[str, int] = Field(default_factory=dict)
    theme_distribution: dict[str, int] = Field(default_factory=dict)
    rejection_reasons: dict[str, int] = Field(default_factory=dict)


class DatasetManifest(BaseModel):
    """Top-level portable manifest for a generated scene dataset."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0", min_length=1)
    dataset_id: str = Field(min_length=1)
    master_seed: int = Field(ge=0)
    generation_config: dict[str, Any] = Field(default_factory=dict)
    renderer_info: dict[str, str] = Field(default_factory=dict)
    summary_metrics: DatasetSummaryMetrics
    scenes: list[SceneArtifactEntry] = Field(default_factory=list)
