"""Programmatic SVG symbol generators for FlowTrace industrial components.

Every operating state is encoded via distinct geometry/fill patterns AND explicit
text markings so diagrams remain 100% interpretable in monochrome without color.
"""

from __future__ import annotations

import html

from flowtrace.renderer.themes import ThemePalette
from flowtrace.schemas.scene import Component, ComponentState, ComponentType

_STATE_TAG: dict[ComponentState, str] = {
    ComponentState.ACTIVE: "ACTIVE",
    ComponentState.EMPTY: "EMPTY",
    ComponentState.FULL: "FULL",
    ComponentState.ISOLATED: "ISOL",
    ComponentState.ON: "ON",
    ComponentState.OFF: "OFF",
    ComponentState.OPEN: "OPEN",
    ComponentState.CLOSED: "CLOSED",
    ComponentState.BLOCKED: "BLK",
    ComponentState.FAULT: "FLT",
}

_ORIENTATION_ANGLE: dict[str, int] = {
    "right": 0,
    "down": 90,
    "left": 180,
    "up": 270,
}


def _render_label(
    comp: Component,
    palette: ThemePalette,
    *,
    font_size: float = 10.5,
) -> str:
    cid = html.escape(comp.component_id)
    if comp.component_type == ComponentType.JUNCTION and comp.state == ComponentState.ACTIVE:
        text = cid
    else:
        tag = _STATE_TAG.get(comp.state, comp.state.value.upper())
        text = f"{cid} [{tag}]"

    x, y = comp.position.x, comp.position.y
    label_pos = comp.attributes.get("label_pos", "bottom")
    if comp.component_type in (ComponentType.SOURCE_TANK, ComponentType.DESTINATION_TANK):
        hh = 28.0
    elif comp.component_type == ComponentType.JUNCTION:
        hh = 10.0
    elif comp.component_type == ComponentType.PUMP:
        hh = 22.0
    else:
        hh = 18.0

    ty = (y - hh - 10.0) if label_pos == "top" else (y + hh + 18.0)
    scale = font_size / 10.5
    pill_w = max(38.0, len(text) * 6.5 * scale + 10.0)
    pill_x = x - pill_w / 2.0
    pill_y = ty - 11.0
    text_color = (
        palette.inactive_accent
        if not comp.permits_flow()
        else palette.text_primary
    )
    return (
        f'<rect x="{pill_x:.1f}" y="{pill_y:.1f}" width="{pill_w:.1f}" height="15" '
        f'rx="3" fill="{palette.badge_bg}" stroke="{palette.grid_line}" stroke-width="0.8"/>'
        f'<text x="{x:.1f}" y="{ty:.1f}" text-anchor="middle" '
        f'font-family="DejaVu Sans, Arial, sans-serif" font-size="{font_size}" font-weight="700" '
        f'fill="{text_color}">{text}</text>'
    )


def render_component_svg(
    comp: Component,
    palette: ThemePalette,
    *,
    font_size: float = 10.5,
) -> str:
    """Render a single Component node as an SVG `<g>` element with metadata."""
    x, y = comp.position.x, comp.position.y
    ctype = comp.component_type
    state = comp.state
    orientation = str(comp.attributes.get("orientation", "right"))
    angle = _ORIENTATION_ANGLE.get(orientation, 0)

    shapes: list[str] = []
    if ctype == ComponentType.SOURCE_TANK:
        # Rounded cylindrical supply tank with top vent & liquid level
        shapes.append(
            f'<rect x="{x - 24:.1f}" y="{y - 26:.1f}" width="48" height="52" rx="7" '
            f'fill="{palette.symbol_fill}" stroke="{palette.symbol_stroke}" stroke-width="2.2"/>'
        )
        if state == ComponentState.ACTIVE:
            shapes.append(
                f'<rect x="{x - 21:.1f}" y="{y - 4:.1f}" width="42" height="27" rx="3" '
                f'fill="{palette.tank_liquid_fill}" stroke="none"/>'
            )
            shapes.append(
                f'<line x1="{x - 21:.1f}" y1="{y - 4:.1f}" x2="{x + 21:.1f}" y2="{y - 4:.1f}" '
                f'stroke="{palette.active_accent}" stroke-width="1.6"/>'
            )
        elif state == ComponentState.EMPTY:
            shapes.append(
                f'<rect x="{x - 18:.1f}" y="{y - 18:.1f}" width="36" height="36" rx="3" '
                f'fill="none" stroke="{palette.inactive_accent}" stroke-width="1.4" '
                f'stroke-dasharray="4 3"/>'
            )
        else:
            shapes.append(
                f'<line x1="{x - 18:.1f}" y1="{y - 18:.1f}" x2="{x + 18:.1f}" y2="{y + 18:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2.2"/>'
            )
        shapes.append(
            f'<text x="{x:.1f}" y="{y - 10:.1f}" text-anchor="middle" '
            f'font-family="DejaVu Sans, Arial, sans-serif" font-size="9.5" font-weight="700" '
            f'fill="{palette.text_primary}">SRC</text>'
        )

    elif ctype == ComponentType.DESTINATION_TANK:
        # Receiving tank with open top funnel collar & bottom base flange
        shapes.append(
            f'<rect x="{x - 24:.1f}" y="{y - 24:.1f}" width="48" height="48" rx="4" '
            f'fill="{palette.symbol_fill}" stroke="{palette.symbol_stroke}" stroke-width="2.2"/>'
        )
        shapes.append(
            f'<polyline points="{x - 28:.1f},{y - 24:.1f} {x - 24:.1f},{y - 24:.1f} '
            f'{x + 24:.1f},{y - 24:.1f} {x + 28:.1f},{y - 24:.1f}" '
            f'fill="none" stroke="{palette.symbol_stroke}" stroke-width="2.6"/>'
        )
        if state == ComponentState.ACTIVE:
            shapes.append(
                f'<line x1="{x - 18:.1f}" y1="{y + 12:.1f}" x2="{x + 18:.1f}" y2="{y + 12:.1f}" '
                f'stroke="{palette.active_accent}" stroke-width="1.6" stroke-dasharray="3 2"/>'
            )
        elif state == ComponentState.FULL:
            shapes.append(
                f'<rect x="{x - 21:.1f}" y="{y - 20:.1f}" width="42" height="41" '
                f'fill="{palette.closed_fill}" opacity="0.25"/>'
            )
            shapes.append(
                f'<line x1="{x - 20:.1f}" y1="{y - 14:.1f}" x2="{x + 20:.1f}" y2="{y - 14:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2"/>'
            )
        else:
            shapes.append(
                f'<line x1="{x - 18:.1f}" y1="{y - 18:.1f}" x2="{x + 18:.1f}" y2="{y + 18:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2.2"/>'
            )
        shapes.append(
            f'<text x="{x:.1f}" y="{y + 2:.1f}" text-anchor="middle" '
            f'font-family="DejaVu Sans, Arial, sans-serif" font-size="9.5" font-weight="700" '
            f'fill="{palette.text_primary}">DST</text>'
        )

    elif ctype == ComponentType.PUMP:
        # Centrifugal pump circle with impeller triangle oriented to flow
        stroke_c = palette.active_accent if state == ComponentState.ON else palette.inactive_accent
        dash = "" if state == ComponentState.ON else ' stroke-dasharray="4 3"'
        shapes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="20" fill="{palette.symbol_fill}" '
            f'stroke="{stroke_c}" stroke-width="2.4"{dash}/>'
        )
        # Base pedestal
        shapes.append(
            f'<line x1="{x - 14:.1f}" y1="{y + 21:.1f}" x2="{x + 14:.1f}" y2="{y + 21:.1f}" '
            f'stroke="{palette.symbol_stroke}" stroke-width="2"/>'
        )
        # Oriented impeller triangle
        imp_fill = palette.active_accent if state == ComponentState.ON else "none"
        shapes.append(
            f'<g transform="rotate({angle} {x:.1f} {y:.1f})">'
            f'<polygon points="{x - 9:.1f},{y - 10:.1f} {x + 12:.1f},{y:.1f} '
            f'{x - 9:.1f},{y + 10:.1f}" '
            f'fill="{imp_fill}" stroke="{stroke_c}" stroke-width="1.8"/>'
            f'</g>'
        )
        if state == ComponentState.FAULT:
            shapes.append(
                f'<line x1="{x - 13:.1f}" y1="{y - 13:.1f}" x2="{x + 13:.1f}" y2="{y + 13:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2.2"/>'
            )
            shapes.append(
                f'<line x1="{x - 13:.1f}" y1="{y + 13:.1f}" x2="{x + 13:.1f}" y2="{y - 13:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2.2"/>'
            )

    elif ctype == ComponentType.VALVE:
        # Isolation valve: hollow bowtie (OPEN), solid + stop bar (CLOSED), hollow + X (FAULT)
        is_open = state == ComponentState.OPEN
        is_closed = state == ComponentState.CLOSED
        stroke_c = palette.active_accent if is_open else palette.inactive_accent
        fill_c = palette.closed_fill if is_closed else palette.symbol_fill
        valve_glyph = (
            f'<polygon points="{x - 20:.1f},{y - 13:.1f} {x:.1f},{y:.1f} '
            f'{x - 20:.1f},{y + 13:.1f}" '
            f'fill="{fill_c}" stroke="{stroke_c}" stroke-width="2"/>'
            f'<polygon points="{x + 20:.1f},{y - 13:.1f} {x:.1f},{y:.1f} '
            f'{x + 20:.1f},{y + 13:.1f}" '
            f'fill="{fill_c}" stroke="{stroke_c}" stroke-width="2"/>'
            f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x:.1f}" y2="{y - 17:.1f}" '
            f'stroke="{stroke_c}" stroke-width="1.8"/>'
            f'<line x1="{x - 9:.1f}" y1="{y - 17:.1f}" x2="{x + 9:.1f}" y2="{y - 17:.1f}" '
            f'stroke="{stroke_c}" stroke-width="2.2"/>'
        )
        if is_closed:
            valve_glyph += (
                f'<line x1="{x:.1f}" y1="{y - 14:.1f}" x2="{x:.1f}" y2="{y + 14:.1f}" '
                f'stroke="{palette.symbol_fill}" stroke-width="2.4"/>'
                f'<line x1="{x:.1f}" y1="{y - 14:.1f}" x2="{x:.1f}" y2="{y + 14:.1f}" '
                f'stroke="{stroke_c}" stroke-width="1.4"/>'
            )
        elif state == ComponentState.FAULT:
            valve_glyph += (
                f'<line x1="{x - 13:.1f}" y1="{y - 13:.1f}" x2="{x + 13:.1f}" y2="{y + 13:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2.2"/>'
                f'<line x1="{x - 13:.1f}" y1="{y + 13:.1f}" x2="{x + 13:.1f}" y2="{y - 13:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2.2"/>'
            )
        shapes.append(f'<g transform="rotate({angle} {x:.1f} {y:.1f})">{valve_glyph}</g>')

    elif ctype == ComponentType.CHECK_VALVE:
        # Directional check valve: housing + bold forward triangle + vertical seat stop bar
        is_active = state == ComponentState.ACTIVE
        stroke_c = palette.active_accent if is_active else palette.inactive_accent
        tri_fill = palette.active_accent if is_active else palette.closed_fill
        shapes.append(
            f'<rect x="{x - 20:.1f}" y="{y - 15:.1f}" width="40" height="30" rx="5" '
            f'fill="{palette.symbol_fill}" stroke="{stroke_c}" stroke-width="2"/>'
        )
        inner = (
            f'<polygon points="{x - 11:.1f},{y - 9:.1f} {x + 7:.1f},{y:.1f} '
            f'{x - 11:.1f},{y + 9:.1f}" '
            f'fill="{tri_fill}" stroke="{stroke_c}" stroke-width="1.5"/>'
            f'<line x1="{x + 9:.1f}" y1="{y - 10:.1f}" x2="{x + 9:.1f}" y2="{y + 10:.1f}" '
            f'stroke="{stroke_c}" stroke-width="2.6"/>'
        )
        shapes.append(f'<g transform="rotate({angle} {x:.1f} {y:.1f})">{inner}</g>')
        if not is_active:
            shapes.append(
                f'<line x1="{x - 14:.1f}" y1="{y + 12:.1f}" x2="{x + 14:.1f}" y2="{y - 12:.1f}" '
                f'stroke="{palette.symbol_fill}" stroke-width="2.8"/>'
            )
            shapes.append(
                f'<line x1="{x - 14:.1f}" y1="{y + 12:.1f}" x2="{x + 14:.1f}" y2="{y - 12:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="1.8"/>'
            )

    elif ctype == ComponentType.JUNCTION:
        is_active = state == ComponentState.ACTIVE
        fill_c = palette.pipe_stroke if is_active else palette.symbol_fill
        stroke_c = palette.symbol_stroke if is_active else palette.inactive_accent
        shapes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="9" fill="{palette.symbol_fill}" '
            f'stroke="{stroke_c}" stroke-width="2"/>'
        )
        shapes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5.5" fill="{fill_c}"/>'
        )
        if not is_active:
            shapes.append(
                f'<line x1="{x - 6:.1f}" y1="{y - 6:.1f}" x2="{x + 6:.1f}" y2="{y + 6:.1f}" '
                f'stroke="{palette.inactive_accent}" stroke-width="2"/>'
            )

    elif ctype == ComponentType.FILTER:
        # Inline strainer/filter: diamond housing with dotted screen or cross-hatch
        is_active = state == ComponentState.ACTIVE
        stroke_c = palette.active_accent if is_active else palette.inactive_accent
        shapes.append(
            f'<polygon points="{x:.1f},{y - 17:.1f} {x + 22:.1f},{y:.1f} '
            f'{x:.1f},{y + 17:.1f} {x - 22:.1f},{y:.1f}" '
            f'fill="{palette.symbol_fill}" stroke="{stroke_c}" stroke-width="2"/>'
        )
        shapes.append(
            f'<line x1="{x:.1f}" y1="{y - 13:.1f}" x2="{x:.1f}" y2="{y + 13:.1f}" '
            f'stroke="{stroke_c}" stroke-width="1.8" stroke-dasharray="3 2"/>'
        )
        if not is_active:
            shapes.append(
                f'<line x1="{x - 10:.1f}" y1="{y - 7:.1f}" x2="{x + 10:.1f}" y2="{y + 7:.1f}" '
                f'stroke="{stroke_c}" stroke-width="2"/>'
            )
            shapes.append(
                f'<line x1="{x - 10:.1f}" y1="{y + 7:.1f}" x2="{x + 10:.1f}" y2="{y - 7:.1f}" '
                f'stroke="{stroke_c}" stroke-width="2"/>'
            )

    shapes.append(_render_label(comp, palette, font_size=font_size))
    cid_esc = html.escape(comp.component_id)
    return (
        f'<g id="comp-{cid_esc}" class="ft-component" '
        f'data-component-id="{cid_esc}" '
        f'data-component-type="{ctype.value}" '
        f'data-state="{state.value}">'
        + "".join(shapes)
        + "</g>"
    )
