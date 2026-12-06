"""Programmatic SVG diagram renderer for FlowTrace SceneGraphs."""

from __future__ import annotations

import html
import math

from flowtrace.generator.layout import (
    GRID_STEP,
    HEADER_HEIGHT,
    LEGEND_HEIGHT,
    find_orthogonal_crossings,
)
from flowtrace.renderer.symbols import render_component_svg
from flowtrace.renderer.themes import RenderStyleOptions, ThemePalette, get_theme_palette
from flowtrace.schemas.generation import VisualTheme
from flowtrace.schemas.scene import Connection, ConnectionRole, ConnectionState, Point2D, SceneGraph


def _build_pipe_path_d(
    points: list[Point2D],
    crossings_on_conn: list[tuple[float, float]],
) -> str:
    """Build an SVG path string with semicircular bridge hops at vertical crossings."""
    if len(points) < 2:
        return ""

    hop_r = 6.0
    parts: list[str] = [f"M {points[0].x:.1f} {points[0].y:.1f}"]
    for i in range(len(points) - 1):
        p1, p2 = points[i], points[i + 1]
        if p1.x == p2.x and crossings_on_conn:
            # Vertical segment: check if any crossing lies strictly on this segment
            vx = p1.x
            going_down = p2.y > p1.y
            ymin, ymax = min(p1.y, p2.y), max(p1.y, p2.y)
            seg_hops = sorted(
                (
                    cy
                    for cx, cy in crossings_on_conn
                    if abs(cx - vx) < 1e-3 and ymin + hop_r < cy < ymax - hop_r
                ),
                reverse=not going_down,
            )
            for cy in seg_hops:
                if going_down:
                    parts.append(f"L {vx:.1f} {cy - hop_r:.1f}")
                    parts.append(f"A {hop_r:.1f} {hop_r:.1f} 0 0 1 {vx:.1f} {cy + hop_r:.1f}")
                else:
                    parts.append(f"L {vx:.1f} {cy + hop_r:.1f}")
                    parts.append(f"A {hop_r:.1f} {hop_r:.1f} 0 0 0 {vx:.1f} {cy - hop_r:.1f}")
        parts.append(f"L {p2.x:.1f} {p2.y:.1f}")
    return " ".join(parts)


def _midpoint_arrow(points: list[Point2D], fill: str) -> str:
    """Render a crisp directional flow chevron at the longest segment midpoint."""
    if len(points) < 2:
        return ""
    best_idx = 0
    best_len = -1.0
    for i in range(len(points) - 1):
        seg_len = abs(points[i + 1].x - points[i].x) + abs(points[i + 1].y - points[i].y)
        if seg_len > best_len:
            best_len = seg_len
            best_idx = i
    if best_len < 22.0:
        return ""
    a, b = points[best_idx], points[best_idx + 1]
    mx = (a.x + b.x) / 2.0
    my = (a.y + b.y) / 2.0
    angle = math.degrees(math.atan2(b.y - a.y, b.x - a.x))
    return (
        f'<polygon points="-5,-4 5,0 -5,4" fill="{fill}" '
        f'transform="translate({mx:.1f},{my:.1f}) rotate({angle:.1f})"/>'
    )


def _render_connection_svg(
    conn: Connection,
    crossings_on_conn: list[tuple[float, float]],
    palette: ThemePalette,
    *,
    pipe_stroke_width: float = 2.6,
) -> str:
    pts = conn.geometry
    if len(pts) < 2:
        return ""
    is_bypass = conn.role == ConnectionRole.BYPASS
    is_blocked = conn.state == ConnectionState.BLOCKED
    stroke = palette.inactive_accent if is_blocked else (
        palette.bypass_stroke if is_bypass else palette.pipe_stroke
    )
    dash = ' stroke-dasharray="7 4"' if is_bypass else ""
    d = _build_pipe_path_d(pts, crossings_on_conn)
    mid_arrow = _midpoint_arrow(pts, stroke)

    cid = html.escape(conn.connection_id)
    src = html.escape(conn.source_id)
    dst = html.escape(conn.target_id)
    return (
        f'<g id="conn-{cid}" class="ft-connection" '
        f'data-connection-id="{cid}" data-source="{src}" data-target="{dst}" '
        f'data-role="{conn.role.value}" data-state="{conn.state.value}">'
        f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{pipe_stroke_width}" '
        f'stroke-linejoin="round" stroke-linecap="round"{dash} '
        f'marker-end="url(#ft-arrow)"/>'
        f'{mid_arrow}'
        f"</g>"
    )


def _render_legend_svg(canvas_w: int, canvas_h: int, palette: ThemePalette) -> str:
    """Render a compact technical legend bar along the bottom of the schematic."""
    ly = canvas_h - LEGEND_HEIGHT + 8
    lw = canvas_w - 32
    lh = LEGEND_HEIGHT - 18
    mid_y = ly + 32

    items: list[str] = [
        f'<rect x="16" y="{ly}" width="{lw}" height="{lh}" rx="6" '
        f'fill="{palette.legend_bg}" stroke="{palette.border_stroke}" stroke-width="1.2"/>',
        f'<text x="28" y="{ly + 16}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" font-weight="700" fill="{palette.text_muted}">LEGEND</text>',
    ]

    # Distribute compact legend entries cleanly across the bottom strip
    col_step = max(112.0, (lw - 30) / 8.0)
    x0 = 36.0

    # 1. Source Tank
    sx = x0
    items.append(
        f'<rect x="{sx}" y="{mid_y - 9}" width="16" height="18" rx="3" '
        f'fill="{palette.tank_liquid_fill}" stroke="{palette.symbol_stroke}" stroke-width="1.4"/>'
        f'<text x="{sx + 22}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Source Tank</text>'
    )

    # 2. Dest Tank
    sx = x0 + col_step
    items.append(
        f'<rect x="{sx}" y="{mid_y - 9}" width="16" height="18" rx="2" '
        f'fill="{palette.symbol_fill}" stroke="{palette.symbol_stroke}" stroke-width="1.4"/>'
        f'<line x1="{sx - 2}" y1="{mid_y - 9}" x2="{sx + 18}" y2="{mid_y - 9}" '
        f'stroke="{palette.symbol_stroke}" stroke-width="1.8"/>'
        f'<text x="{sx + 22}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Dest Tank</text>'
    )

    # 3. Pump ON / OFF
    sx = x0 + col_step * 2
    items.append(
        f'<circle cx="{sx + 8}" cy="{mid_y}" r="8" fill="{palette.symbol_fill}" '
        f'stroke="{palette.active_accent}" stroke-width="1.6"/>'
        f'<polygon points="{sx + 4},{mid_y - 4} {sx + 13},{mid_y} {sx + 4},{mid_y + 4}" '
        f'fill="{palette.active_accent}"/>'
        f'<text x="{sx + 22}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Pump (ON/OFF)</text>'
    )

    # 4. Valve OPEN
    sx = x0 + col_step * 3
    items.append(
        f'<polygon points="{sx},{mid_y - 6} {sx + 8},{mid_y} {sx},{mid_y + 6}" '
        f'fill="{palette.symbol_fill}" stroke="{palette.active_accent}" stroke-width="1.4"/>'
        f'<polygon points="{sx + 16},{mid_y - 6} {sx + 8},{mid_y} {sx + 16},{mid_y + 6}" '
        f'fill="{palette.symbol_fill}" stroke="{palette.active_accent}" stroke-width="1.4"/>'
        f'<text x="{sx + 22}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Valve OPEN</text>'
    )

    # 5. Valve CLOSED
    sx = x0 + col_step * 4
    items.append(
        f'<polygon points="{sx},{mid_y - 6} {sx + 8},{mid_y} {sx},{mid_y + 6}" '
        f'fill="{palette.closed_fill}" stroke="{palette.inactive_accent}" stroke-width="1.4"/>'
        f'<polygon points="{sx + 16},{mid_y - 6} {sx + 8},{mid_y} {sx + 16},{mid_y + 6}" '
        f'fill="{palette.closed_fill}" stroke="{palette.inactive_accent}" stroke-width="1.4"/>'
        f'<line x1="{sx + 8}" y1="{mid_y - 7}" x2="{sx + 8}" y2="{mid_y + 7}" '
        f'stroke="{palette.symbol_fill}" stroke-width="1.8"/>'
        f'<text x="{sx + 22}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Valve CLOSED</text>'
    )

    # 6. Check Valve & Filter
    sx = x0 + col_step * 5
    items.append(
        f'<rect x="{sx}" y="{mid_y - 7}" width="18" height="14" rx="2" '
        f'fill="{palette.symbol_fill}" stroke="{palette.active_accent}" stroke-width="1.4"/>'
        f'<polygon points="{sx + 4},{mid_y - 4} {sx + 11},{mid_y} {sx + 4},{mid_y + 4}" '
        f'fill="{palette.active_accent}"/>'
        f'<line x1="{sx + 13}" y1="{mid_y - 5}" x2="{sx + 13}" y2="{mid_y + 5}" '
        f'stroke="{palette.active_accent}" stroke-width="1.6"/>'
        f'<text x="{sx + 23}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Check Valve</text>'
    )
    items.append(
        f'<polygon points="{sx + 9},{mid_y + 11} {sx + 18},{mid_y + 18} '
        f'{sx + 9},{mid_y + 25} {sx},{mid_y + 18}" '
        f'fill="{palette.symbol_fill}" stroke="{palette.active_accent}" stroke-width="1.3"/>'
        f'<line x1="{sx + 9}" y1="{mid_y + 13}" x2="{sx + 9}" y2="{mid_y + 23}" '
        f'stroke="{palette.active_accent}" stroke-width="1.2" stroke-dasharray="2 1.5"/>'
        f'<text x="{sx + 23}" y="{mid_y + 21}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9" fill="{palette.text_muted}">Inline Filter</text>'
    )

    # 7. Junction vs Crossing
    sx = x0 + col_step * 6
    items.append(
        f'<circle cx="{sx + 7}" cy="{mid_y}" r="4.5" fill="{palette.pipe_stroke}" '
        f'stroke="{palette.symbol_stroke}" stroke-width="1.2"/>'
        f'<text x="{sx + 16}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Junction</text>'
    )
    items.append(
        f'<line x1="{sx}" y1="{mid_y + 18}" x2="{sx + 16}" y2="{mid_y + 18}" '
        f'stroke="{palette.pipe_stroke}" stroke-width="1.5"/>'
        f'<path d="M {sx + 8} {mid_y + 24} L {sx + 8} {mid_y + 21} '
        f'A 3 3 0 0 1 {sx + 8} {mid_y + 15} L {sx + 8} {mid_y + 12}" '
        f'fill="none" stroke="{palette.pipe_stroke}" stroke-width="1.5"/>'
        f'<text x="{sx + 20}" y="{mid_y + 21}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9" fill="{palette.text_muted}">Crossing (no join)</text>'
    )

    # 8. Pipe / Bypass / Flow
    sx = x0 + col_step * 7
    items.append(
        f'<line x1="{sx}" y1="{mid_y}" x2="{sx + 20}" y2="{mid_y}" '
        f'stroke="{palette.pipe_stroke}" stroke-width="2" marker-end="url(#ft-arrow)"/>'
        f'<text x="{sx + 25}" y="{mid_y + 4}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9.5" fill="{palette.text_primary}">Flow Pipe</text>'
    )
    items.append(
        f'<line x1="{sx}" y1="{mid_y + 18}" x2="{sx + 20}" y2="{mid_y + 18}" '
        f'stroke="{palette.bypass_stroke}" stroke-width="1.8" stroke-dasharray="5 3"/>'
        f'<text x="{sx + 25}" y="{mid_y + 21}" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="9" fill="{palette.text_muted}">Bypass Line</text>'
    )

    return f'<g id="ft-legend">{"".join(items)}</g>'


def render_scene_svg(
    scene: SceneGraph,
    *,
    theme: VisualTheme = VisualTheme.ENGINEERING,
    style: RenderStyleOptions | None = None,
) -> str:
    """Render a laid-out SceneGraph into a self-contained deterministic SVG string."""
    opts = style if style is not None else RenderStyleOptions()
    palette = get_theme_palette(theme)
    canvas_w = int(scene.metadata.get("canvas_width", 1120))
    canvas_h = int(scene.metadata.get("canvas_height", 640))
    # Guarantee minimum legend width so legend items never overlap
    canvas_w = max(canvas_w, 1024)
    canvas_h = max(canvas_h, 420)

    crossings = find_orthogonal_crossings(scene)
    crossings_by_vert_conn: dict[str, list[tuple[float, float]]] = {}
    for cx, cy, cid_v, _cid_h in crossings:
        crossings_by_vert_conn.setdefault(cid_v, []).append((cx, cy))

    # Subtle engineering grid pattern
    grid_lines: list[str] = []
    step = GRID_STEP * 4
    for gx in range(step, canvas_w, step):
        grid_lines.append(
            f'<line x1="{gx}" y1="{HEADER_HEIGHT}" x2="{gx}" y2="{canvas_h - LEGEND_HEIGHT}" '
            f'stroke="{palette.grid_line}" stroke-width="0.6" opacity="{opts.grid_opacity}"/>'
        )
    for gy in range(HEADER_HEIGHT + step, canvas_h - LEGEND_HEIGHT, step):
        grid_lines.append(
            f'<line x1="16" y1="{gy}" x2="{canvas_w - 16}" y2="{gy}" '
            f'stroke="{palette.grid_line}" stroke-width="0.6" opacity="{opts.grid_opacity}"/>'
        )

    conn_svgs = [
        _render_connection_svg(
            conn,
            crossings_by_vert_conn.get(conn.connection_id, []),
            palette,
            pipe_stroke_width=opts.pipe_stroke_width,
        )
        for conn in scene.connections
    ]
    comp_svgs = [
        render_component_svg(comp, palette, font_size=opts.font_size)
        for comp in scene.components
    ]

    scene_tag = html.escape(scene.scene_id.upper())
    header = (
        f'<g id="ft-header">'
        f'<rect x="16" y="12" width="{canvas_w - 32}" height="{HEADER_HEIGHT - 16}" rx="4" '
        f'fill="{palette.legend_bg}" stroke="{palette.border_stroke}" stroke-width="1.2"/>'
        f'<text x="28" y="34" font-family="DejaVu Sans, Arial, sans-serif" '
        f'font-size="12" font-weight="700" fill="{palette.text_primary}">'
        f'FLOWTRACE PROCESS SCHEMATIC &#x2014; {scene_tag}</text>'
        f'<text x="{canvas_w - 28}" y="34" text-anchor="end" '
        f'font-family="DejaVu Sans, Arial, sans-serif" font-size="10" fill="{palette.text_muted}">'
        f'SIMPLIFIED CONNECTIVITY DIAGRAM</text>'
        f"</g>"
    )

    legend = _render_legend_svg(canvas_w, canvas_h, palette)

    return (
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{canvas_w}" height="{canvas_h}" viewBox="0 0 {canvas_w} {canvas_h}" '
        f'data-scene-id="{html.escape(scene.scene_id)}" data-theme="{theme.value}">'
        f"<defs>"
        f'<marker id="ft-arrow" viewBox="0 0 10 10" refX="8" refY="5" '
        f'markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">'
        f'<path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="{palette.arrow_fill}"/>'
        f"</marker>"
        f"</defs>"
        f'<rect x="0" y="0" width="{canvas_w}" height="{canvas_h}" fill="{palette.background}"/>'
        f'<rect x="8" y="8" width="{canvas_w - 16}" height="{canvas_h - 16}" rx="6" '
        f'fill="{palette.panel_fill}" stroke="{palette.border_stroke}" stroke-width="1.4"/>'
        f'<g id="ft-grid">{"".join(grid_lines)}</g>'
        f"{header}"
        f'<g id="ft-connections">{"".join(conn_svgs)}</g>'
        f'<g id="ft-components">{"".join(comp_svgs)}</g>'
        f"{legend}"
        f"</svg>\n"
    )
