"""Procedural industrial topology generation, spatial layout, and dataset pipeline."""

from flowtrace.generator.difficulty import (
    DIFFICULTY_PROFILES,
    DifficultyProfile,
    get_difficulty_profile,
    resolve_difficulty_schedule,
)
from flowtrace.generator.layout import (
    LayoutError,
    find_orthogonal_crossings,
    layout_and_route_scene,
)
from flowtrace.generator.pipeline import (
    GeneratedSceneBundle,
    GenerationError,
    generate_scene_dataset,
    generate_validated_scene,
)
from flowtrace.generator.topology import (
    compute_canonical_hash,
    compute_structural_metrics,
    generate_topology,
)

__all__ = [
    "DIFFICULTY_PROFILES",
    "DifficultyProfile",
    "GeneratedSceneBundle",
    "GenerationError",
    "LayoutError",
    "compute_canonical_hash",
    "compute_structural_metrics",
    "find_orthogonal_crossings",
    "generate_scene_dataset",
    "generate_topology",
    "generate_validated_scene",
    "get_difficulty_profile",
    "layout_and_route_scene",
    "resolve_difficulty_schedule",
]
