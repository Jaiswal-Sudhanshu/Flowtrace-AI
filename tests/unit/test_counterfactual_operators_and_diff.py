"""Unit tests for counterfactual intervention operators, immutability, and semantic/visual diff."""

from __future__ import annotations

from tests.fixtures.scene_fixtures import make_bypass_route, make_open_linear_chain

from flowtrace.counterfactual.diff import verify_semantic_and_layout_invariance
from flowtrace.counterfactual.operators import (
    apply_appearance_intervention,
    apply_bypass_availability_intervention,
    apply_direction_reversal_intervention,
    apply_pump_state_intervention,
    apply_valve_state_intervention,
)
from flowtrace.counterfactual.visual_diff import compute_visual_diff
from flowtrace.generator.layout import layout_and_route_scene
from flowtrace.renderer.raster import rasterize_svg_to_png
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.schemas.counterfactual import InterventionOperator, PairCategory
from flowtrace.schemas.generation import VisualTheme
from flowtrace.schemas.scene import ComponentState, Point2D


def _layout_and_render(scene, theme: VisualTheme = VisualTheme.ENGINEERING, style=None):
    hints = {c.component_id: (i, 0) for i, c in enumerate(scene.components)}
    laid = layout_and_route_scene(scene, hints, set())
    svg = render_scene_svg(laid, theme=theme, style=style)
    png, _, _ = rasterize_svg_to_png(svg)
    return laid, svg, png


def test_valve_and_pump_interventions_preserve_original_and_layout() -> None:
    orig_laid, _, orig_png = _layout_and_render(make_open_linear_chain())
    snapshot_json = orig_laid.to_json()

    # Valve OPEN -> CLOSED
    v_res = apply_valve_state_intervention(orig_laid, "V01")
    assert orig_laid.to_json() == snapshot_json  # original immutable
    assert v_res.original_value == "open"
    assert v_res.modified_value == "closed"
    assert v_res.twin_scene.component_map()["V01"].state == ComponentState.CLOSED

    sem_v = verify_semantic_and_layout_invariance(
        orig_laid,
        v_res.twin_scene,
        pair_category=PairCategory.ANSWER_CHANGING_SEMANTIC,
        operator=InterventionOperator.VALVE_STATE,
        target_id="V01",
    )
    assert sem_v.semantic_difference_count == 1
    assert sem_v.layout_invariance_verified is True
    assert sem_v.errors == []

    # Toggle CLOSED -> OPEN back on twin
    v_back = apply_valve_state_intervention(v_res.twin_scene, "V01")
    assert v_back.modified_value == "open"

    # Pump ON -> OFF -> ON
    p_res = apply_pump_state_intervention(orig_laid, "P01")
    assert orig_laid.to_json() == snapshot_json
    assert p_res.original_value == "on"
    assert p_res.modified_value == "off"
    p_back = apply_pump_state_intervention(p_res.twin_scene, "P01")
    assert p_back.modified_value == "on"

    # Visual diff detects target region change cleanly
    twin_svg = render_scene_svg(v_res.twin_scene)
    twin_png, _, _ = rasterize_svg_to_png(twin_svg)
    vdiff, v_errs = compute_visual_diff(
        orig_laid,
        orig_png,
        twin_png,
        pair_category=PairCategory.ANSWER_CHANGING_SEMANTIC,
        operator=InterventionOperator.VALVE_STATE,
        target_id="V01",
    )
    assert v_errs == []
    assert vdiff.dimensions_match is True
    assert vdiff.changed_pixel_count > 0
    assert vdiff.target_region_changed is True
    assert vdiff.unrelated_region_max_fraction == 0.0


def test_bypass_availability_and_direction_reversal_operators() -> None:
    bypass_scene, _, _ = _layout_and_render(make_bypass_route(bypass_open=True))
    b_res = apply_bypass_availability_intervention(bypass_scene, "V02")
    assert b_res.operator == InterventionOperator.BYPASS_AVAILABILITY
    assert b_res.modified_value == "closed"

    sem_b = verify_semantic_and_layout_invariance(
        bypass_scene,
        b_res.twin_scene,
        pair_category=PairCategory.ANSWER_CHANGING_SEMANTIC,
        operator=InterventionOperator.BYPASS_AVAILABILITY,
        target_id="V02",
    )
    assert sem_b.errors == []
    assert sem_b.semantic_difference_count == 1

    # Direction reversal on E01 (T01 -> J01)
    d_res = apply_direction_reversal_intervention(bypass_scene, "E01")
    assert d_res.original_value == "T01->J01"
    assert d_res.modified_value == "J01->T01"
    sem_d = verify_semantic_and_layout_invariance(
        bypass_scene,
        d_res.twin_scene,
        pair_category=PairCategory.ANSWER_CHANGING_SEMANTIC,
        operator=InterventionOperator.DIRECTION_REVERSAL,
        target_id="E01",
    )
    assert sem_d.errors == []
    assert sem_d.semantic_difference_count == 1


def test_appearance_interventions_zero_semantic_diff_nonzero_visual_diff() -> None:
    orig_laid, _, orig_png = _layout_and_render(make_open_linear_chain())

    for op in (
        InterventionOperator.THEME_MONOCHROME,
        InterventionOperator.THEME_BLUEPRINT,
        InterventionOperator.STROKE_WEIGHT,
        InterventionOperator.FONT_SCALE,
    ):
        app = apply_appearance_intervention(orig_laid, op, original_theme=VisualTheme.ENGINEERING)
        sem = verify_semantic_and_layout_invariance(
            orig_laid,
            app.twin_scene,
            pair_category=PairCategory.APPEARANCE_ONLY,
            operator=op,
            target_id=None,
        )
        assert sem.semantic_difference_count == 0
        assert sem.layout_invariance_verified is True
        assert sem.errors == []

        twin_svg = render_scene_svg(app.twin_scene, theme=app.theme, style=app.style_options)
        twin_png, _, _ = rasterize_svg_to_png(twin_svg)
        vdiff, v_errs = compute_visual_diff(
            orig_laid,
            orig_png,
            twin_png,
            pair_category=PairCategory.APPEARANCE_ONLY,
            operator=op,
            target_id=None,
        )
        assert v_errs == []
        assert vdiff.changed_pixel_count > 0


def test_visual_and_semantic_diff_reject_unchanged_and_unintended_changes() -> None:
    orig_laid, _, orig_png = _layout_and_render(make_open_linear_chain())

    # Unchanged PNG must fail
    _, errs_same = compute_visual_diff(
        orig_laid,
        orig_png,
        orig_png,
        pair_category=PairCategory.ANSWER_CHANGING_SEMANTIC,
        operator=InterventionOperator.VALVE_STATE,
        target_id="V01",
    )
    assert any(e.startswith("unchanged_image") for e in errs_same)

    # Shifted component position fails layout invariance
    moved = orig_laid.model_copy(
        update={
            "components": [
                c.model_copy(update={"position": Point2D(x=c.position.x + 15.0, y=c.position.y)})
                if c.component_id == "P01"
                else c
                for c in orig_laid.components
            ]
        }
    )
    sem_moved = verify_semantic_and_layout_invariance(
        orig_laid,
        moved,
        pair_category=PairCategory.APPEARANCE_ONLY,
        operator=InterventionOperator.THEME_MONOCHROME,
        target_id=None,
    )
    assert sem_moved.layout_invariance_verified is False
    assert sem_moved.errors
