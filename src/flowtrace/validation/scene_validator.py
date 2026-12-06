"""Automated geometric, structural, SVG, and PNG validation for generated scenes."""

from __future__ import annotations

import io
import xml.etree.ElementTree as ET

import networkx as nx
from PIL import Image, ImageStat

from flowtrace.generator.layout import (
    HEADER_HEIGHT,
    LEGEND_HEIGHT,
    Rect,
    _segment_intersects_rect,
    component_body_rect,
    component_label_rect,
)
from flowtrace.schemas.generation import (
    SceneValidationResult,
    TopologyFamily,
    ValidationCheckRecord,
)
from flowtrace.schemas.scene import (
    ALLOWED_STATES_BY_COMPONENT,
    ComponentType,
    ConnectionRole,
    SceneGraph,
)

_FORBIDDEN_SVG_SUBSTRINGS = ("ground_truth", "reference_answer", "difficulty")


def _check_topology_characteristics(
    scene: SceneGraph,
    expected_topology: TopologyFamily | None,
) -> tuple[bool, str]:
    if expected_topology is None:
        return True, "no topology constraint specified"

    g = nx.DiGraph()
    for c in scene.components:
        g.add_node(c.component_id, ctype=c.component_type)
    for e in scene.connections:
        g.add_edge(e.source_id, e.target_id)

    sources = [c for c in scene.components if c.component_type == ComponentType.SOURCE_TANK]
    dests = [c for c in scene.components if c.component_type == ComponentType.DESTINATION_TANK]
    bypasses = [e for e in scene.connections if e.role == ConnectionRole.BYPASS]
    has_cycle = not nx.is_directed_acyclic_graph(g)

    if expected_topology == TopologyFamily.LINEAR:
        ok = (
            len(sources) == 1
            and len(dests) == 1
            and not has_cycle
            and all(g.out_degree(n) <= 1 and g.in_degree(n) <= 1 for n in g.nodes)
        )
        return ok, f"sources={len(sources)}, dests={len(dests)}, has_cycle={has_cycle}"

    if expected_topology == TopologyFamily.PARALLEL_BRANCHING:
        branch_nodes = sum(1 for n in g.nodes if g.out_degree(n) > 1)
        ok = len(dests) >= 2 and branch_nodes >= 1 and not has_cycle
        return ok, f"dests={len(dests)}, branch_nodes={branch_nodes}"

    if expected_topology == TopologyFamily.BYPASS:
        ok = len(bypasses) >= 1 and not has_cycle
        return ok, f"bypass_edges={len(bypasses)}, has_cycle={has_cycle}"

    if expected_topology == TopologyFamily.CONVERGING:
        merge_nodes = sum(1 for n in g.nodes if g.in_degree(n) > 1)
        ok = len(sources) >= 2 and merge_nodes >= 1 and not has_cycle
        return ok, f"sources={len(sources)}, merge_nodes={merge_nodes}"

    if expected_topology == TopologyFamily.MULTI_STAGE:
        branch_or_merge = sum(
            1 for n in g.nodes if g.out_degree(n) > 1 or g.in_degree(n) > 1
        )
        ok = branch_or_merge >= 1 and not has_cycle and len(scene.components) >= 6
        return ok, f"branch_or_merge={branch_or_merge}, nodes={len(scene.components)}"

    if expected_topology == TopologyFamily.RECIRCULATION:
        ok = has_cycle and len(sources) >= 1 and len(dests) >= 1
        return ok, f"has_cycle={has_cycle}, sources={len(sources)}, dests={len(dests)}"

    return False, f"Unknown topology family: {expected_topology!r}"


def validate_scene_bundle(
    scene: SceneGraph,
    svg_text: str,
    png_bytes: bytes,
    *,
    expected_topology: TopologyFamily | None = None,
) -> SceneValidationResult:
    """Independently validate graph, geometry, SVG DOM consistency, and PNG decoding."""
    checks: list[ValidationCheckRecord] = []
    errors: list[str] = []

    def record(name: str, passed: bool, detail: str) -> None:
        checks.append(ValidationCheckRecord(name=name, passed=passed, detail=detail))
        if not passed:
            errors.append(f"{name}: {detail}")

    # 1. Unique IDs & valid endpoints
    comp_ids = [c.component_id for c in scene.components]
    conn_ids = [e.connection_id for e in scene.connections]
    comp_map = scene.component_map()
    record(
        "unique_component_ids",
        len(comp_ids) == len(set(comp_ids)),
        f"{len(comp_ids)} components",
    )
    record(
        "unique_connection_ids",
        len(conn_ids) == len(set(conn_ids)),
        f"{len(conn_ids)} connections",
    )
    endpoints_ok = all(
        e.source_id in comp_map and e.target_id in comp_map and e.source_id != e.target_id
        for e in scene.connections
    )
    record("valid_connection_endpoints", endpoints_ok, f"{len(scene.connections)} edges checked")

    # 2. Component types & operating states
    states_ok = all(
        c.component_type in ALLOWED_STATES_BY_COMPONENT
        and c.state in ALLOWED_STATES_BY_COMPONENT[c.component_type]
        for c in scene.components
    )
    record("valid_component_states", states_ok, "all component types & states valid")

    # 3. Source & destination presence + physical connectivity
    sources = [c for c in scene.components if c.component_type == ComponentType.SOURCE_TANK]
    dests = [c for c in scene.components if c.component_type == ComponentType.DESTINATION_TANK]
    record(
        "source_and_destination_present",
        len(sources) >= 1 and len(dests) >= 1,
        f"sources={len(sources)}, destinations={len(dests)}",
    )

    g = nx.DiGraph()
    for c in scene.components:
        g.add_node(c.component_id)
    for e in scene.connections:
        g.add_edge(e.source_id, e.target_id)
    weakly_connected = nx.is_weakly_connected(g) if g.number_of_nodes() > 0 else False
    record(
        "physical_connectivity",
        weakly_connected,
        f"nodes={g.number_of_nodes()}, edges={g.number_of_edges()}",
    )

    # 4. Expected topology characteristics
    topo_ok, topo_detail = _check_topology_characteristics(scene, expected_topology)
    record("topology_characteristics", topo_ok, topo_detail)

    # 5. Canvas bounds, component overlaps, and label clipping
    canvas_w = float(scene.metadata.get("canvas_width", 1120))
    canvas_h = float(scene.metadata.get("canvas_height", 640))
    canvas_w = max(canvas_w, 1024.0)
    canvas_h = max(canvas_h, 420.0)
    safe_area = Rect(16.0, float(HEADER_HEIGHT), canvas_w - 16.0, canvas_h - float(LEGEND_HEIGHT))

    bounds_ok = True
    bounds_msg = "all components and labels within safe canvas"
    body_rects: list[tuple[str, Rect]] = []
    label_rects: list[tuple[str, Rect]] = []
    for comp in scene.components:
        b_rect = component_body_rect(comp)
        l_rect = component_label_rect(comp)
        body_rects.append((comp.component_id, b_rect))
        label_rects.append((comp.component_id, l_rect))
        if (
            b_rect.x1 < safe_area.x1
            or b_rect.x2 > safe_area.x2
            or b_rect.y1 < safe_area.y1
            or b_rect.y2 > safe_area.y2
        ):
            bounds_ok = False
            bounds_msg = f"component {comp.component_id} body outside safe canvas"
            break
        if (
            l_rect.x1 < safe_area.x1
            or l_rect.x2 > safe_area.x2
            or l_rect.y1 < safe_area.y1
            or l_rect.y2 > safe_area.y2
        ):
            bounds_ok = False
            bounds_msg = f"component {comp.component_id} label clipped outside safe canvas"
            break
    record("canvas_bounds_and_label_clipping", bounds_ok, bounds_msg)

    overlap_ok = True
    overlap_msg = "no component or label overlaps"
    for i in range(len(body_rects)):
        cid_a, ba = body_rects[i]
        _, la = label_rects[i]
        for j in range(i + 1, len(body_rects)):
            cid_b, bb = body_rects[j]
            _, lb = label_rects[j]
            if ba.intersects(bb) or ba.intersects(lb) or la.intersects(bb) or la.intersects(lb):
                overlap_ok = False
                overlap_msg = f"overlap between {cid_a} and {cid_b}"
                break
        if not overlap_ok:
            break
    record("no_component_overlaps", overlap_ok, overlap_msg)

    # 6. Orthogonal pipeline routing & collision check
    routing_ok = True
    routing_msg = "all pipelines orthogonal and collision-free"
    for conn in scene.connections:
        pts = conn.geometry
        if len(pts) < 2:
            routing_ok = False
            routing_msg = f"connection {conn.connection_id} missing routed geometry"
            break
        for idx in range(len(pts) - 1):
            p1, p2 = pts[idx], pts[idx + 1]
            if p1.x != p2.x and p1.y != p2.y:
                routing_ok = False
                routing_msg = f"connection {conn.connection_id} has non-orthogonal segment"
                break
            for cid, brect in body_rects:
                if cid in (conn.source_id, conn.target_id):
                    continue
                if _segment_intersects_rect(p1, p2, brect):
                    routing_ok = False
                    routing_msg = f"connection {conn.connection_id} passes through {cid}"
                    break
            if not routing_ok:
                break
        if not routing_ok:
            break
    record("valid_pipeline_routing", routing_ok, routing_msg)

    # 7. SVG XML validity & scene-to-SVG consistency
    svg_comp_count = 0
    svg_conn_count = 0
    svg_valid = False
    svg_consistent = False
    svg_detail = ""
    try:
        root = ET.fromstring(svg_text)
        svg_valid = root.tag.endswith("svg")
        svg_w = float(root.attrib.get("width", "0"))
        svg_h = float(root.attrib.get("height", "0"))
        if svg_w <= 0 or svg_h <= 0:
            svg_valid = False
            svg_detail = "SVG width/height must be positive"
        else:
            svg_detail = f"SVG {int(svg_w)}x{int(svg_h)}"

        # Check no leaked answer/difficulty hints in visible SVG text
        lower_text = "".join(root.itertext()).lower()
        leaked = [kw for kw in _FORBIDDEN_SVG_SUBSTRINGS if kw in lower_text]
        record(
            "no_answer_leakage_in_svg",
            len(leaked) == 0,
            "clean" if not leaked else f"found forbidden text: {leaked}",
        )

        # Verify component & connection metadata, labels, and directional arrows in SVG
        svg_comps: dict[str, tuple[str, str]] = {}
        svg_conns: dict[str, tuple[str, str]] = {}
        missing_labels: list[str] = []
        missing_arrows: list[str] = []
        has_arrow_marker = False
        for elem in root.iter():
            if elem.tag.endswith("marker") and elem.attrib.get("id") == "ft-arrow":
                has_arrow_marker = True
            cid = elem.attrib.get("data-component-id")
            if cid is not None:
                svg_comps[cid] = (
                    elem.attrib.get("data-component-type", ""),
                    elem.attrib.get("data-state", ""),
                )
                comp_text = "".join(elem.itertext())
                if cid not in comp_text:
                    missing_labels.append(cid)
            eid = elem.attrib.get("data-connection-id")
            if eid is not None:
                svg_conns[eid] = (
                    elem.attrib.get("data-source", ""),
                    elem.attrib.get("data-target", ""),
                )
                has_marker_end = any(
                    child.tag.endswith("path")
                    and child.attrib.get("marker-end") == "url(#ft-arrow)"
                    for child in elem
                )
                if not has_marker_end:
                    missing_arrows.append(eid)

        record(
            "component_labels_rendered",
            len(missing_labels) == 0,
            "all labels rendered" if not missing_labels else f"missing labels: {missing_labels}",
        )
        record(
            "directional_arrows_present",
            has_arrow_marker and len(missing_arrows) == 0,
            (
                f"marker={has_arrow_marker}, conns={len(svg_conns)}"
                if has_arrow_marker and not missing_arrows
                else f"marker={has_arrow_marker}, missing_arrows={missing_arrows}"
            ),
        )

        svg_comp_count = len(svg_comps)
        svg_conn_count = len(svg_conns)

        expected_comps = {
            c.component_id: (c.component_type.value, c.state.value) for c in scene.components
        }
        expected_conns = {
            e.connection_id: (e.source_id, e.target_id) for e in scene.connections
        }
        svg_consistent = svg_comps == expected_comps and svg_conns == expected_conns
        consistency_detail = (
            f"svg_comps={svg_comp_count}/{len(expected_comps)}, "
            f"svg_conns={svg_conn_count}/{len(expected_conns)}"
        )
    except ET.ParseError as exc:
        svg_detail = f"XML parse error: {exc}"
        consistency_detail = "skipped due to invalid SVG XML"
        record("no_answer_leakage_in_svg", False, "SVG XML parse failed")
        record("component_labels_rendered", False, "SVG XML parse failed")
        record("directional_arrows_present", False, "SVG XML parse failed")

    record("valid_svg_structure", svg_valid, svg_detail)
    record("svg_scene_consistency", svg_consistent, consistency_detail)

    # 8. PNG decoding & pixel non-blank verification
    png_ok = False
    png_w = 0
    png_h = 0
    png_detail = ""
    try:
        with Image.open(io.BytesIO(png_bytes)) as im_verify:
            im_verify.verify()
        with Image.open(io.BytesIO(png_bytes)) as im:
            png_w, png_h = im.size
            rgb = im.convert("RGB")
            stddev = sum(ImageStat.Stat(rgb).stddev)
            png_ok = im.format == "PNG" and png_w > 0 and png_h > 0 and stddev > 1.0
            png_detail = f"PNG {png_w}x{png_h}, stddev={stddev:.2f}"
    except Exception as exc:
        png_detail = f"PNG decode failure: {exc}"

    record("valid_png_rendering", png_ok, png_detail)

    return SceneValidationResult(
        scene_id=scene.scene_id,
        passed=all(c.passed for c in checks),
        checks=checks,
        errors=errors,
        svg_component_count=svg_comp_count,
        svg_connection_count=svg_conn_count,
        png_width=png_w,
        png_height=png_h,
    )
