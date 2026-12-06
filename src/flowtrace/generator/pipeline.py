"""End-to-end deterministic scene dataset generation and validation pipeline."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import platform
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

from flowtrace import __version__
from flowtrace.generator.difficulty import resolve_difficulty_schedule
from flowtrace.generator.layout import LayoutError, layout_and_route_scene
from flowtrace.generator.topology import (
    compute_canonical_hash,
    compute_structural_metrics,
    generate_topology,
)
from flowtrace.renderer.contact_sheet import build_contact_sheet
from flowtrace.renderer.raster import RenderingError, rasterize_svg_to_png
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.schemas.generation import (
    DatasetManifest,
    DatasetSummaryMetrics,
    SceneArtifactEntry,
    SceneValidationResult,
    StructuralMetrics,
    TopologyFamily,
    VisualTheme,
)
from flowtrace.schemas.scene import SceneGraph
from flowtrace.seed import SeedContext, derive_seed


class GenerationError(RuntimeError):
    """Raised when dataset generation fails or would overwrite an existing dataset."""


@dataclass(frozen=True, slots=True)
class GeneratedSceneBundle:
    """Complete in-memory artifacts for a single validated scene."""

    scene: SceneGraph
    svg_text: str
    png_bytes: bytes
    validation: SceneValidationResult
    topology_family: TopologyFamily
    difficulty: int
    theme: VisualTheme
    structural_metrics: StructuralMetrics


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _resolve_topology_schedule(
    count: int,
    topology: TopologyFamily | str,
    rng_seed: int,
    salt: str,
) -> list[TopologyFamily]:
    if isinstance(topology, TopologyFamily):
        return [topology] * count
    normalized = topology.strip().lower()
    if normalized == "all":
        families = list(TopologyFamily)
        rng = SeedContext(base_seed=rng_seed, salt=salt).python_rng("topology_schedule")
        schedule = [families[i % len(families)] for i in range(count)]
        rng.shuffle(schedule)
        return schedule
    return [TopologyFamily(normalized)] * count


def _resolve_theme_schedule(
    count: int,
    theme: VisualTheme | str,
    rng_seed: int,
    salt: str,
) -> list[VisualTheme]:
    if isinstance(theme, VisualTheme):
        return [theme] * count
    normalized = theme.strip().lower()
    if normalized == "mixed":
        themes = list(VisualTheme)
        rng = SeedContext(base_seed=rng_seed, salt=salt).python_rng("theme_schedule")
        schedule = [themes[i % len(themes)] for i in range(count)]
        rng.shuffle(schedule)
        return schedule
    return [VisualTheme(normalized)] * count


def generate_validated_scene(
    *,
    seed: int,
    topology_family: TopologyFamily,
    difficulty: int,
    theme: VisualTheme = VisualTheme.ENGINEERING,
    png_width: int | None = None,
    salt: str = "flowtrace-v1",
) -> GeneratedSceneBundle:
    """Generate, lay out, render, and validate a single scene deterministically."""
    from flowtrace.validation.scene_validator import validate_scene_bundle

    draft_scene, hints, back_edges = generate_topology(
        seed=seed,
        topology_family=topology_family,
        difficulty=difficulty,
        salt=salt,
    )
    positioned = layout_and_route_scene(
        draft_scene,
        hints,
        back_edges,
        is_linear=(topology_family == TopologyFamily.LINEAR),
    )
    metrics = compute_structural_metrics(positioned)
    meta = dict(positioned.metadata)
    meta["theme"] = theme.value
    meta["structural_metrics"] = metrics.model_dump()
    pre_hash_scene = positioned.model_copy(update={"metadata": meta})
    canonical_hash = compute_canonical_hash(pre_hash_scene)
    meta["canonical_hash"] = canonical_hash
    final_scene = pre_hash_scene.model_copy(
        update={"scene_id": f"scene_{canonical_hash[:12]}", "metadata": meta}
    )

    svg_text = render_scene_svg(final_scene, theme=theme)
    png_bytes, _, _ = rasterize_svg_to_png(svg_text, width=png_width)
    validation = validate_scene_bundle(
        final_scene,
        svg_text,
        png_bytes,
        expected_topology=topology_family,
    )
    if not validation.passed:
        raise GenerationError("; ".join(validation.errors))

    return GeneratedSceneBundle(
        scene=final_scene,
        svg_text=svg_text,
        png_bytes=png_bytes,
        validation=validation,
        topology_family=topology_family,
        difficulty=difficulty,
        theme=theme,
        structural_metrics=metrics,
    )


def generate_scene_dataset(
    *,
    output_dir: Path,
    count: int,
    master_seed: int,
    difficulty: str | int = "mixed",
    topology: TopologyFamily | str = "all",
    theme: VisualTheme | str = VisualTheme.ENGINEERING,
    png_width: int | None = None,
    overwrite: bool = False,
    contact_sheet: bool = False,
    max_retries_per_scene: int = 8,
    salt: str = "flowtrace-v1",
) -> DatasetManifest:
    """Generate a validated, portable scene dataset directory with manifest."""
    if count <= 0:
        raise GenerationError(f"count must be a positive integer, got {count}.")
    if max_retries_per_scene < 0:
        raise GenerationError("max_retries_per_scene cannot be negative.")

    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise GenerationError(
                f"Output directory {output_dir} already exists and is non-empty. "
                "Pass --overwrite to replace it."
            )

    ctx = SeedContext(base_seed=master_seed, salt=salt)
    diff_rng = ctx.python_rng("difficulty_schedule")
    diff_schedule = resolve_difficulty_schedule(count, difficulty, diff_rng)
    topo_schedule = _resolve_topology_schedule(count, topology, master_seed, salt)
    theme_schedule = _resolve_theme_schedule(count, theme, master_seed, salt)

    start_time = time.perf_counter()
    accepted: list[GeneratedSceneBundle] = []
    rejected_attempts = 0
    rejection_reasons: dict[str, int] = {}

    for idx in range(count):
        slot_topo = topo_schedule[idx]
        slot_diff = diff_schedule[idx]
        slot_theme = theme_schedule[idx]
        slot_bundle: GeneratedSceneBundle | None = None

        for attempt in range(max_retries_per_scene + 1):
            attempt_seed = derive_seed(
                master_seed, "scene_slot", idx, "attempt", attempt, salt=salt
            )
            try:
                slot_bundle = generate_validated_scene(
                    seed=attempt_seed,
                    topology_family=slot_topo,
                    difficulty=slot_diff,
                    theme=slot_theme,
                    png_width=png_width,
                    salt=salt,
                )
                break
            except (LayoutError, RenderingError, GenerationError, ValueError) as exc:
                rejected_attempts += 1
                reason_key = str(exc).split(":")[0][:80]
                rejection_reasons[reason_key] = rejection_reasons.get(reason_key, 0) + 1

        if slot_bundle is None:
            raise GenerationError(
                f"Failed to generate valid scene for slot {idx + 1}/{count} "
                f"(topology={slot_topo.value}, difficulty={slot_diff}) after "
                f"{max_retries_per_scene + 1} attempts."
            )
        accepted.append(slot_bundle)

    duration = round(time.perf_counter() - start_time, 3)

    # Write accepted scenes cleanly to disk using relative paths
    scenes_root = output_dir / "scenes"
    if overwrite and scenes_root.exists():
        shutil.rmtree(scenes_root)
    scenes_root.mkdir(parents=True, exist_ok=True)

    artifact_entries: list[SceneArtifactEntry] = []
    sheet_inputs: list[tuple[str, Path]] = []
    topo_dist: dict[str, int] = {}
    diff_dist: dict[str, int] = {}
    theme_dist: dict[str, int] = {}

    for idx, bundle in enumerate(accepted, start=1):
        folder_name = f"scene_{idx:06d}"
        scene_dir = scenes_root / folder_name
        scene_dir.mkdir(parents=True, exist_ok=True)

        scene_json_path = scene_dir / "scene.json"
        svg_path = scene_dir / "diagram.svg"
        png_path = scene_dir / "diagram.png"
        val_path = scene_dir / "validation.json"

        scene_json_bytes = bundle.scene.to_json(indent=2).encode("utf-8")
        svg_bytes = bundle.svg_text.encode("utf-8")
        val_bytes = bundle.validation.model_dump_json(indent=2).encode("utf-8")

        scene_json_path.write_bytes(scene_json_bytes)
        svg_path.write_bytes(svg_bytes)
        png_path.write_bytes(bundle.png_bytes)
        val_path.write_bytes(val_bytes)

        rel_prefix = f"scenes/{folder_name}"
        artifact_entries.append(
            SceneArtifactEntry(
                scene_id=bundle.scene.scene_id,
                seed=bundle.scene.seed,
                topology_family=bundle.topology_family,
                difficulty=bundle.difficulty,
                theme=bundle.theme,
                structural_metrics=bundle.structural_metrics,
                relative_paths={
                    "scene_json": f"{rel_prefix}/scene.json",
                    "diagram_svg": f"{rel_prefix}/diagram.svg",
                    "diagram_png": f"{rel_prefix}/diagram.png",
                    "validation_json": f"{rel_prefix}/validation.json",
                },
                checksums={
                    "scene_json_sha256": _sha256_bytes(scene_json_bytes),
                    "diagram_svg_sha256": _sha256_bytes(svg_bytes),
                    "diagram_png_sha256": _sha256_bytes(bundle.png_bytes),
                },
            )
        )

        topo_key = bundle.topology_family.value
        diff_key = str(bundle.difficulty)
        theme_key = bundle.theme.value
        topo_dist[topo_key] = topo_dist.get(topo_key, 0) + 1
        diff_dist[diff_key] = diff_dist.get(diff_key, 0) + 1
        theme_dist[theme_key] = theme_dist.get(theme_key, 0) + 1

        if len(sheet_inputs) < 9:
            caption = f"{folder_name} | {topo_key} | L{bundle.difficulty} | {theme_key}"
            sheet_inputs.append((caption, png_path))

    if contact_sheet and sheet_inputs:
        build_contact_sheet(sheet_inputs, output_dir / "contact_sheet.png", columns=3)

    avg_components = round(
        sum(b.structural_metrics.node_count for b in accepted) / len(accepted), 2
    )
    avg_edges = round(
        sum(b.structural_metrics.edge_count for b in accepted) / len(accepted), 2
    )

    dataset_id_seed = json.dumps(
        {
            "master_seed": master_seed,
            "count": count,
            "difficulty": str(difficulty),
            "topology": str(topology),
            "theme": str(theme),
            "scene_ids": [e.scene_id for e in artifact_entries],
        },
        sort_keys=True,
    ).encode("utf-8")
    dataset_id = f"ds_{hashlib.sha256(dataset_id_seed).hexdigest()[:12]}"

    manifest = DatasetManifest(
        dataset_id=dataset_id,
        master_seed=master_seed,
        generation_config={
            "count": count,
            "difficulty": str(difficulty),
            "topology": str(topology),
            "theme": str(theme),
            "png_width": png_width,
            "max_retries_per_scene": max_retries_per_scene,
        },
        renderer_info={
            "flowtrace_version": __version__,
            "python_version": platform.python_version(),
            "resvg_py_version": importlib.metadata.version("resvg-py"),
            "pillow_version": importlib.metadata.version("pillow"),
            "networkx_version": importlib.metadata.version("networkx"),
        },
        summary_metrics=DatasetSummaryMetrics(
            requested_count=count,
            accepted_count=len(accepted),
            rejected_attempts=rejected_attempts,
            duration_seconds=duration,
            avg_components=avg_components,
            avg_edges=avg_edges,
            topology_distribution=dict(sorted(topo_dist.items())),
            difficulty_distribution=dict(sorted(diff_dist.items())),
            theme_distribution=dict(sorted(theme_dist.items())),
            rejection_reasons=rejection_reasons,
        ),
        scenes=artifact_entries,
    )

    manifest_path = output_dir / "manifest.json"
    manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return manifest
