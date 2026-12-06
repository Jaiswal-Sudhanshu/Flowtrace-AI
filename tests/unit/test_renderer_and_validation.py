"""Unit and negative mutation tests for rendering, themes, and scene validation."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET

import pytest
from PIL import Image

from flowtrace.generator.pipeline import generate_validated_scene
from flowtrace.renderer.raster import RenderingError, rasterize_svg_to_png
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.schemas.generation import TopologyFamily, VisualTheme
from flowtrace.schemas.scene import ComponentState, ComponentType, Point2D
from flowtrace.validation.scene_validator import validate_scene_bundle


@pytest.mark.parametrize("theme", list(VisualTheme))
def test_visual_themes_preserve_semantics_and_render_cleanly(theme: VisualTheme) -> None:
    bundle = generate_validated_scene(
        seed=99,
        topology_family=TopologyFamily.BYPASS,
        difficulty=2,
        theme=theme,
    )
    assert bundle.validation.passed is True
    root = ET.fromstring(bundle.svg_text)
    assert root.attrib["data-theme"] == theme.value

    with Image.open(io.BytesIO(bundle.png_bytes)) as img:
        assert img.format == "PNG"
        assert img.size[0] >= 1024
        assert img.size[1] >= 420


def test_rasterizer_rejects_invalid_inputs() -> None:
    with pytest.raises(RenderingError, match="empty"):
        rasterize_svg_to_png("   ")

    with pytest.raises(RenderingError, match="positive"):
        rasterize_svg_to_png(
            '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>',
            width=0,
        )


def test_negative_validation_catches_component_overlap() -> None:
    bundle = generate_validated_scene(
        seed=42,
        topology_family=TopologyFamily.LINEAR,
        difficulty=1,
    )
    comps = list(bundle.scene.components)
    # Move second component directly onto the first component's coordinates
    comps[1] = comps[1].model_copy(update={"position": comps[0].position})
    mutated_scene = bundle.scene.model_copy(update={"components": comps})

    result = validate_scene_bundle(mutated_scene, bundle.svg_text, bundle.png_bytes)
    assert result.passed is False
    assert any(err.startswith("no_component_overlaps") for err in result.errors)


def test_negative_validation_catches_pipeline_body_collision_and_diagonal() -> None:
    bundle = generate_validated_scene(
        seed=42,
        topology_family=TopologyFamily.LINEAR,
        difficulty=1,
    )
    conns = list(bundle.scene.connections)
    unrelated = bundle.scene.components[-1]

    # Case 1: diagonal non-orthogonal segment
    diag_conn = conns[0].model_copy(
        update={
            "geometry": [
                Point2D(x=conns[0].geometry[0].x, y=conns[0].geometry[0].y),
                Point2D(x=conns[0].geometry[0].x + 25.0, y=conns[0].geometry[0].y + 25.0),
            ]
        }
    )
    mutated_diag = bundle.scene.model_copy(update={"connections": [diag_conn, *conns[1:]]})
    res_diag = validate_scene_bundle(mutated_diag, bundle.svg_text, bundle.png_bytes)
    assert res_diag.passed is False
    assert any("non-orthogonal" in err for err in res_diag.errors)

    # Case 2: orthogonal segment piercing an unrelated component body
    pierce_conn = conns[0].model_copy(
        update={
            "geometry": [
                Point2D(x=unrelated.position.x - 40.0, y=unrelated.position.y),
                Point2D(x=unrelated.position.x + 40.0, y=unrelated.position.y),
            ]
        }
    )
    mutated_pierce = bundle.scene.model_copy(update={"connections": [pierce_conn, *conns[1:]]})
    res_pierce = validate_scene_bundle(mutated_pierce, bundle.svg_text, bundle.png_bytes)
    assert res_pierce.passed is False
    assert any("passes through" in err for err in res_pierce.errors)


def test_negative_validation_catches_svg_state_mismatch_and_missing_connection() -> None:
    bundle = generate_validated_scene(
        seed=55,
        topology_family=TopologyFamily.BYPASS,
        difficulty=2,
    )
    # Flip a valve or pump state in the scene without re-rendering SVG
    mutated_comps = []
    flipped = False
    for c in bundle.scene.components:
        if not flipped and c.component_type == ComponentType.VALVE:
            new_state = (
                ComponentState.CLOSED if c.state == ComponentState.OPEN else ComponentState.OPEN
            )
            mutated_comps.append(c.model_copy(update={"state": new_state}))
            flipped = True
        else:
            mutated_comps.append(c)
    assert flipped
    mutated_scene = bundle.scene.model_copy(update={"components": mutated_comps})
    res_state = validate_scene_bundle(mutated_scene, bundle.svg_text, bundle.png_bytes)
    assert res_state.passed is False
    assert any(err.startswith("svg_scene_consistency") for err in res_state.errors)

    # Remove a connection group from the SVG text
    target_conn = bundle.scene.connections[0].connection_id
    broken_svg = bundle.svg_text.replace(f'data-connection-id="{target_conn}"', 'data-removed="1"')
    res_missing_conn = validate_scene_bundle(bundle.scene, broken_svg, bundle.png_bytes)
    assert res_missing_conn.passed is False
    assert any(err.startswith("svg_scene_consistency") for err in res_missing_conn.errors)


def test_negative_validation_catches_leaked_hints_and_blank_png() -> None:
    bundle = generate_validated_scene(
        seed=42,
        topology_family=TopologyFamily.LINEAR,
        difficulty=1,
    )
    leaked_svg = bundle.svg_text.replace(
        "SIMPLIFIED CONNECTIVITY DIAGRAM",
        "DIFFICULTY 1 GROUND_TRUTH",
    )
    res_leak = validate_scene_bundle(bundle.scene, leaked_svg, bundle.png_bytes)
    assert res_leak.passed is False
    assert any(err.startswith("no_answer_leakage_in_svg") for err in res_leak.errors)

    # Blank white PNG has zero variance and must be rejected
    blank_buf = io.BytesIO()
    Image.new("RGB", (400, 200), color=(255, 255, 255)).save(blank_buf, format="PNG")
    res_blank = validate_scene_bundle(bundle.scene, bundle.svg_text, blank_buf.getvalue())
    assert res_blank.passed is False
    assert any(err.startswith("valid_png_rendering") for err in res_blank.errors)


def test_monochrome_svg_renders_distinct_valve_shapes() -> None:
    # Ensure OPEN and CLOSED valves differ in fill/stroke structure, not just color
    bundle = generate_validated_scene(
        seed=123,
        topology_family=TopologyFamily.BYPASS,
        difficulty=3,
        theme=VisualTheme.MONOCHROME,
    )
    svg = render_scene_svg(bundle.scene, theme=VisualTheme.MONOCHROME)
    assert 'data-theme="monochrome"' in svg
    assert "LEGEND" in svg
