"""Deterministic grid layout and obstacle-aware orthogonal A* pipeline router."""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass

from flowtrace.schemas.scene import Component, ComponentType, Connection, Point2D, SceneGraph

GRID_STEP = 16
CELL_W = 208  # 13 * 16
CELL_H = 160  # 10 * 16
LEFT_MARGIN = 96  # 6 * 16
TOP_MARGIN = 128  # 8 * 16 (leaves room for 52px header + top routing corridors)
RIGHT_MARGIN = 96
BOTTOM_CLEARANCE = 144  # space for bottom bypasses + legend bar
LEGEND_HEIGHT = 88
HEADER_HEIGHT = 52


class LayoutError(RuntimeError):
    """Raised when a collision-free orthogonal schematic layout cannot be built."""


@dataclass(frozen=True, slots=True)
class Rect:
    """Axis-aligned rectangle in canvas pixel coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float

    def intersects(self, other: Rect) -> bool:
        return not (
            self.x2 <= other.x1
            or self.x1 >= other.x2
            or self.y2 <= other.y1
            or self.y1 >= other.y2
        )

    def contains_point(self, x: float, y: float) -> bool:
        return self.x1 <= x <= self.x2 and self.y1 <= y <= self.y2


def component_body_half_size(ctype: ComponentType) -> tuple[float, float]:
    """Return half-width and half-height of a component symbol body."""
    if ctype in (ComponentType.SOURCE_TANK, ComponentType.DESTINATION_TANK):
        return (28.0, 28.0)
    if ctype == ComponentType.JUNCTION:
        return (10.0, 10.0)
    if ctype == ComponentType.PUMP:
        return (22.0, 22.0)
    if ctype == ComponentType.FILTER:
        return (24.0, 18.0)
    return (24.0, 18.0)


def component_body_rect(comp: Component, pad: float = 0.0) -> Rect:
    """Return the component's symbol body bounding rectangle."""
    hw, hh = component_body_half_size(comp.component_type)
    return Rect(
        comp.position.x - hw - pad,
        comp.position.y - hh - pad,
        comp.position.x + hw + pad,
        comp.position.y + hh + pad,
    )


def component_label_rect(comp: Component, pad: float = 0.0) -> Rect:
    """Return the component's text label bounding rectangle."""
    x, y = comp.position.x, comp.position.y
    _, hh = component_body_half_size(comp.component_type)
    label_pos = comp.attributes.get("label_pos", "bottom")
    half_w = 48.0
    if label_pos == "top":
        return Rect(x - half_w - pad, y - hh - 28.0 - pad, x + half_w + pad, y - hh - 4.0 + pad)
    return Rect(x - half_w - pad, y + hh + 4.0 - pad, x + half_w + pad, y + hh + 28.0 + pad)


def _assign_grid_cells(
    scene: SceneGraph,
    node_hints: dict[str, tuple[int, int]],
    *,
    is_linear: bool,
) -> dict[str, tuple[int, int]]:
    """Assign each component to a unique `(col, row)` grid cell."""
    if is_linear:
        # Order nodes by topological stage along the single chain and fold serpentine
        ordered = sorted(
            scene.components,
            key=lambda c: (node_hints[c.component_id][0], c.component_id),
        )
        max_cols = 7
        cells: dict[str, tuple[int, int]] = {}
        for idx, comp in enumerate(ordered):
            row = idx // max_cols
            col_in_row = idx % max_cols
            col = col_in_row if row % 2 == 0 else (max_cols - 1 - col_in_row)
            cells[comp.component_id] = (col, row)
        return cells

    # Group by forward stage, compressing empty stage gaps
    raw_stages = sorted({node_hints[c.component_id][0] for c in scene.components})
    stage_to_col = {stg: idx for idx, stg in enumerate(raw_stages)}

    by_col: dict[int, list[Component]] = {}
    for comp in scene.components:
        col = stage_to_col[node_hints[comp.component_id][0]]
        by_col.setdefault(col, []).append(comp)

    # Order within each column deterministically by branch_hint, then component_id
    cells = {}
    max_rows_in_any_col = max(len(nodes) for nodes in by_col.values())
    for col, nodes in sorted(by_col.items()):
        nodes.sort(key=lambda c: (node_hints[c.component_id][1], c.component_id))
        # Center shorter columns vertically relative to the tallest column
        offset = (max_rows_in_any_col - len(nodes)) // 2
        for r_idx, comp in enumerate(nodes):
            cells[comp.component_id] = (col, offset + r_idx)

    return cells


def _port_coord(comp: Component, side: str) -> tuple[int, int]:
    """Return grid-aligned port point strictly outside the component obstacle box."""
    cx = int(round(comp.position.x / GRID_STEP))
    cy = int(round(comp.position.y / GRID_STEP))
    b_rect = component_body_rect(comp, pad=8.0)
    l_rect = component_label_rect(comp, pad=4.0)
    label_pos = comp.attributes.get("label_pos", "bottom")

    if side == "right":
        return (int(math.ceil(b_rect.x2 / GRID_STEP)) + 1, cy)
    if side == "left":
        return (int(math.floor(b_rect.x1 / GRID_STEP)) - 1, cy)
    if side == "top":
        top_y = min(b_rect.y1, l_rect.y1) if label_pos == "top" else b_rect.y1
        return (cx, int(math.floor(top_y / GRID_STEP)) - 1)
    if side == "bottom":
        bot_y = max(b_rect.y2, l_rect.y2) if label_pos == "bottom" else b_rect.y2
        return (cx, int(math.ceil(bot_y / GRID_STEP)) + 1)
    raise ValueError(f"Unknown port side: {side!r}")


def _choose_port_sides(
    src: Component,
    dst: Component,
    *,
    is_back_edge: bool,
    branch_index: int,
) -> tuple[str, str]:
    """Select clean exit and entry port sides based on relative layout positions."""
    dx = dst.position.x - src.position.x
    dy = dst.position.y - src.position.y

    if is_back_edge:
        if abs(dx) < 1.0:
            return ("bottom", "top") if dy > 0 else ("top", "bottom")
        if dy > CELL_H * 0.5:
            return ("bottom", "right")
        if dy < -CELL_H * 0.5:
            return ("left", "bottom")
        return ("top", "top")

    if abs(dx) < 1.0:
        return ("bottom", "top") if dy > 0 else ("top", "bottom")
    if dx > 0:
        far_vertical = abs(dy) > CELL_H * 0.75
        if far_vertical and src.component_type == ComponentType.JUNCTION and branch_index > 0:
            return ("bottom" if dy > 0 else "top", "left")
        return ("right", "left")
    # dx < 0 (e.g. serpentine row turn)
    return ("left", "right")


def _astar_orthogonal(
    start: tuple[int, int],
    goal: tuple[int, int],
    *,
    max_gx: int,
    max_gy: int,
    min_gy: int,
    blocked: set[tuple[int, int]],
    used_h_edges: set[tuple[int, int, int]],
    used_v_edges: set[tuple[int, int, int]],
) -> list[tuple[int, int]] | None:
    """Find a collision-free orthogonal path on the integer routing grid."""
    if start == goal:
        return [start]

    # (f_score, g_score, gx, gy, prev_dir)
    # prev_dir: 0=none, 1=horiz, 2=vert
    heap: list[tuple[int, int, int, int, int]] = []
    h0 = abs(goal[0] - start[0]) + abs(goal[1] - start[1])
    heapq.heappush(heap, (h0, 0, start[0], start[1], 0))

    best_g: dict[tuple[int, int, int], int] = {(start[0], start[1], 0): 0}
    parent: dict[tuple[int, int, int], tuple[int, int, int] | None] = {
        (start[0], start[1], 0): None
    }

    dirs = ((1, 0, 1), (-1, 0, 1), (0, 1, 2), (0, -1, 2))
    while heap:
        _, g, x, y, prev_dir = heapq.heappop(heap)
        state = (x, y, prev_dir)
        if g > best_g.get(state, 10**9):
            continue
        if (x, y) == goal:
            path: list[tuple[int, int]] = []
            cur: tuple[int, int, int] | None = state
            while cur is not None:
                path.append((cur[0], cur[1]))
                cur = parent[cur]
            path.reverse()
            return path

        for dx, dy, d_code in dirs:
            nx_g, ny_g = x + dx, y + dy
            if nx_g < 1 or nx_g >= max_gx or ny_g < min_gy or ny_g >= max_gy:
                continue
            if (nx_g, ny_g) != goal and (nx_g, ny_g) in blocked:
                continue

            step_cost = 10
            if prev_dir != 0 and prev_dir != d_code:
                step_cost += 6  # prefer fewer bends

            if d_code == 1:
                seg_key = (min(x, nx_g), max(x, nx_g), y)
                if seg_key in used_h_edges:
                    step_cost += 45  # strongly avoid overlapping parallel pipes
            else:
                seg_key = (min(y, ny_g), max(y, ny_g), x)
                if seg_key in used_v_edges:
                    step_cost += 45

            ng = g + step_cost
            n_state = (nx_g, ny_g, d_code)
            if ng < best_g.get(n_state, 10**9):
                best_g[n_state] = ng
                parent[n_state] = state
                heur = (abs(goal[0] - nx_g) + abs(goal[1] - ny_g)) * 10
                heapq.heappush(heap, (ng + heur, ng, nx_g, ny_g, d_code))

    return None


def _simplify_orthogonal(points: list[Point2D]) -> list[Point2D]:
    """Remove redundant collinear or duplicate points from an orthogonal polyline."""
    if len(points) <= 2:
        return points
    deduped: list[Point2D] = [points[0]]
    for pt in points[1:]:
        if pt != deduped[-1]:
            deduped.append(pt)
    if len(deduped) <= 2:
        return deduped

    cleaned: list[Point2D] = [deduped[0]]
    for i in range(1, len(deduped) - 1):
        p0, p1, p2 = cleaned[-1], deduped[i], deduped[i + 1]
        if (p0.x == p1.x == p2.x) or (p0.y == p1.y == p2.y):
            continue
        cleaned.append(p1)
    if deduped[-1] != cleaned[-1]:
        cleaned.append(deduped[-1])
    return cleaned


def _segment_intersects_rect(p1: Point2D, p2: Point2D, rect: Rect) -> bool:
    """Return True iff orthogonal segment p1->p2 intersects axis-aligned `rect`."""
    sx1, sx2 = min(p1.x, p2.x), max(p1.x, p2.x)
    sy1, sy2 = min(p1.y, p2.y), max(p1.y, p2.y)
    return not (sx2 <= rect.x1 or sx1 >= rect.x2 or sy2 <= rect.y1 or sy1 >= rect.y2)


def find_orthogonal_crossings(scene: SceneGraph) -> list[tuple[float, float, str, str]]:
    """Find clean perpendicular intersections between distinct non-sharing connections."""
    horiz_segs: list[tuple[str, str, str, float, float, float]] = []
    vert_segs: list[tuple[str, str, str, float, float, float]] = []

    for conn in scene.connections:
        pts = conn.geometry
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if a.y == b.y and a.x != b.x:
                horiz_segs.append(
                    (
                        conn.connection_id,
                        conn.source_id,
                        conn.target_id,
                        min(a.x, b.x),
                        max(a.x, b.x),
                        a.y,
                    )
                )
            elif a.x == b.x and a.y != b.y:
                vert_segs.append(
                    (
                        conn.connection_id,
                        conn.source_id,
                        conn.target_id,
                        a.x,
                        min(a.y, b.y),
                        max(a.y, b.y),
                    )
                )

    crossings: list[tuple[float, float, str, str]] = []
    seen_coords: set[tuple[float, float]] = set()
    margin = 10.0
    for cid_h, hs, ht, hx1, hx2, hy in horiz_segs:
        for cid_v, vs, vt, vx, vy1, vy2 in vert_segs:
            if cid_h == cid_v:
                continue
            # Ignore intersections strictly inside shared endpoints (junction/tank attachments)
            if {hs, ht} & {vs, vt}:
                if (hx1 + margin < vx < hx2 - margin) and (vy1 + margin < hy < vy2 - margin):
                    pass
                else:
                    continue
            if (hx1 + 4.0 < vx < hx2 - 4.0) and (vy1 + 4.0 < hy < vy2 - 4.0):
                pt = (vx, hy)
                if pt not in seen_coords:
                    seen_coords.add(pt)
                    crossings.append((vx, hy, cid_v, cid_h))
    return crossings


def layout_and_route_scene(
    scene: SceneGraph,
    node_hints: dict[str, tuple[int, int]],
    back_edges: set[str],
    *,
    is_linear: bool = False,
) -> SceneGraph:
    """Compute collision-free coordinates and orthogonal pipeline routes for a SceneGraph."""
    cells = _assign_grid_cells(scene, node_hints, is_linear=is_linear)
    max_col = max(c for c, _ in cells.values())
    max_row = max(r for _, r in cells.values())

    canvas_w = max(1024, LEFT_MARGIN + (max_col * CELL_W) + RIGHT_MARGIN + 64)
    canvas_h = max(420, TOP_MARGIN + (max_row * CELL_H) + BOTTOM_CLEARANCE + LEGEND_HEIGHT)

    # Snap canvas dimensions to multiples of GRID_STEP
    canvas_w = int(math.ceil(canvas_w / GRID_STEP) * GRID_STEP)
    canvas_h = int(math.ceil(canvas_h / GRID_STEP) * GRID_STEP)

    positioned: dict[str, Component] = {}
    for comp in scene.components:
        col, row = cells[comp.component_id]
        px = float(LEFT_MARGIN + col * CELL_W)
        py = float(TOP_MARGIN + row * CELL_H)
        # Snap center to routing grid
        px = float(round(px / GRID_STEP) * GRID_STEP)
        py = float(round(py / GRID_STEP) * GRID_STEP)
        positioned[comp.component_id] = comp.model_copy(
            update={"position": Point2D(x=px, y=py)}
        )

    # Determine edge port sides and component visual orientations
    out_edges: dict[str, list[Connection]] = {}
    in_edges: dict[str, list[Connection]] = {}
    for conn in scene.connections:
        out_edges.setdefault(conn.source_id, []).append(conn)
        in_edges.setdefault(conn.target_id, []).append(conn)

    # Choose label position ("top" if node uses a bottom port)
    edge_ports: dict[str, tuple[str, str]] = {}
    uses_bottom: set[str] = set()
    for conn in scene.connections:
        src = positioned[conn.source_id]
        dst = positioned[conn.target_id]
        siblings = out_edges[conn.source_id]
        b_idx = siblings.index(conn)
        s_side, t_side = _choose_port_sides(
            src,
            dst,
            is_back_edge=conn.connection_id in back_edges,
            branch_index=b_idx,
        )
        edge_ports[conn.connection_id] = (s_side, t_side)
        if s_side == "bottom":
            uses_bottom.add(src.component_id)
        if t_side == "bottom":
            uses_bottom.add(dst.component_id)

    for cid, comp in list(positioned.items()):
        attrs = dict(comp.attributes)
        attrs["label_pos"] = "top" if cid in uses_bottom else "bottom"
        # Compute flow visual orientation from outgoing/incoming positions
        outs = out_edges.get(cid, [])
        ins = in_edges.get(cid, [])
        ref_dx, ref_dy = 1.0, 0.0
        if outs:
            tgt = positioned[outs[0].target_id]
            ref_dx = tgt.position.x - comp.position.x
            ref_dy = tgt.position.y - comp.position.y
        elif ins:
            src_c = positioned[ins[0].source_id]
            ref_dx = comp.position.x - src_c.position.x
            ref_dy = comp.position.y - src_c.position.y

        if abs(ref_dx) >= abs(ref_dy):
            attrs["orientation"] = "right" if ref_dx >= 0 else "left"
        else:
            attrs["orientation"] = "down" if ref_dy >= 0 else "up"
        positioned[cid] = comp.model_copy(update={"attributes": attrs})

    # Build obstacle grid covering every component body + label rectangle
    max_gx = canvas_w // GRID_STEP
    max_gy = (canvas_h - LEGEND_HEIGHT - 16) // GRID_STEP
    min_gy = (HEADER_HEIGHT + 16) // GRID_STEP

    blocked: set[tuple[int, int]] = set()
    for comp in positioned.values():
        b_rect = component_body_rect(comp, pad=8.0)
        l_rect = component_label_rect(comp, pad=2.0)
        for rect in (b_rect, l_rect):
            gx1 = max(1, int(math.ceil(rect.x1 / GRID_STEP)))
            gx2 = min(max_gx - 1, int(math.floor(rect.x2 / GRID_STEP)))
            gy1 = max(min_gy, int(math.ceil(rect.y1 / GRID_STEP)))
            gy2 = min(max_gy - 1, int(math.floor(rect.y2 / GRID_STEP)))
            for gx in range(gx1, gx2 + 1):
                for gy in range(gy1, gy2 + 1):
                    blocked.add((gx, gy))

    used_h_edges: set[tuple[int, int, int]] = set()
    used_v_edges: set[tuple[int, int, int]] = set()

    # Route longer or back edges after straight short ones for cleaner corridors
    ordered_conns = sorted(
        scene.connections,
        key=lambda c: (
            1 if c.connection_id in back_edges else 0,
            abs(positioned[c.target_id].position.x - positioned[c.source_id].position.x)
            + abs(positioned[c.target_id].position.y - positioned[c.source_id].position.y),
            c.connection_id,
        ),
    )

    routed_map: dict[str, Connection] = {}
    for conn in ordered_conns:
        src = positioned[conn.source_id]
        dst = positioned[conn.target_id]
        s_side, t_side = edge_ports[conn.connection_id]
        start_g = _port_coord(src, s_side)
        goal_g = _port_coord(dst, t_side)

        # Ensure start and goal port grid points are unblocked
        local_blocked = set(blocked)
        local_blocked.discard(start_g)
        local_blocked.discard(goal_g)

        grid_path = _astar_orthogonal(
            start_g,
            goal_g,
            max_gx=max_gx,
            max_gy=max_gy,
            min_gy=min_gy,
            blocked=local_blocked,
            used_h_edges=used_h_edges,
            used_v_edges=used_v_edges,
        )
        if grid_path is None:
            raise LayoutError(
                f"Failed to find orthogonal route for connection {conn.connection_id} "
                f"({conn.source_id} -> {conn.target_id})."
            )

        for i in range(len(grid_path) - 1):
            x1, y1 = grid_path[i]
            x2, y2 = grid_path[i + 1]
            if y1 == y2:
                used_h_edges.add((min(x1, x2), max(x1, x2), y1))
            elif x1 == x2:
                used_v_edges.add((min(y1, y2), max(y1, y2), x1))

        # Prepend source body boundary anchor and append target body boundary anchor
        shw, shh = component_body_half_size(src.component_type)
        thw, thh = component_body_half_size(dst.component_type)

        def _body_anchor(comp: Component, side: str, hw: float, hh: float) -> Point2D:
            if side == "right":
                return Point2D(x=comp.position.x + hw, y=comp.position.y)
            if side == "left":
                return Point2D(x=comp.position.x - hw, y=comp.position.y)
            if side == "top":
                return Point2D(x=comp.position.x, y=comp.position.y - hh)
            return Point2D(x=comp.position.x, y=comp.position.y + hh)

        raw_pts = [_body_anchor(src, s_side, shw, shh)]
        raw_pts.extend(
            Point2D(x=float(gx * GRID_STEP), y=float(gy * GRID_STEP))
            for gx, gy in grid_path
        )
        raw_pts.append(_body_anchor(dst, t_side, thw, thh))
        geom = _simplify_orthogonal(raw_pts)

        # Verify no segment passes through any unrelated component body
        for i in range(len(geom) - 1):
            for other_id, other_comp in positioned.items():
                if other_id in (conn.source_id, conn.target_id):
                    continue
                other_rect = component_body_rect(other_comp, pad=2.0)
                if _segment_intersects_rect(geom[i], geom[i + 1], other_rect):
                    raise LayoutError(
                        f"Routed connection {conn.connection_id} intersects "
                        f"unrelated component {other_id}."
                    )

        routed_map[conn.connection_id] = conn.model_copy(update={"geometry": geom})

    final_conns = [routed_map[c.connection_id] for c in scene.connections]
    final_comps = [positioned[c.component_id] for c in scene.components]

    metadata = dict(scene.metadata)
    metadata["canvas_width"] = canvas_w
    metadata["canvas_height"] = canvas_h

    return scene.model_copy(
        update={
            "components": final_comps,
            "connections": final_conns,
            "metadata": metadata,
        }
    )
