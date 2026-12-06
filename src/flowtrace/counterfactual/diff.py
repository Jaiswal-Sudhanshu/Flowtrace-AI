"""Canonical semantic difference and layout invariance verification."""

from __future__ import annotations

from dataclasses import dataclass, field

from flowtrace.schemas.counterfactual import InterventionOperator, PairCategory
from flowtrace.schemas.scene import SceneGraph


@dataclass(frozen=True, slots=True)
class SemanticDiffReport:
    """Result of canonical semantic and layout comparison between original and twin scenes."""

    semantic_difference_count: int
    layout_invariance_verified: bool
    changed_targets: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def verify_semantic_and_layout_invariance(
    orig_scene: SceneGraph,
    twin_scene: SceneGraph,
    *,
    pair_category: PairCategory,
    operator: InterventionOperator,
    target_id: str | None,
) -> SemanticDiffReport:
    """Compare canonical semantics and layout coordinates between original and twin scenes."""
    errors: list[str] = []
    changed_targets: list[str] = []
    sem_diffs = 0
    layout_ok = True

    # Canvas dimensions invariance
    if orig_scene.metadata.get("canvas_width") != twin_scene.metadata.get(
        "canvas_width"
    ) or orig_scene.metadata.get("canvas_height") != twin_scene.metadata.get("canvas_height"):
        layout_ok = False
        errors.append("layout_invariance: canvas dimensions changed")

    orig_comps = orig_scene.component_map()
    twin_comps = twin_scene.component_map()
    if set(orig_comps.keys()) != set(twin_comps.keys()):
        layout_ok = False
        errors.append("component_id_set_changed")
        sem_diffs += abs(len(orig_comps) - len(twin_comps)) + 1

    for cid in sorted(set(orig_comps.keys()) & set(twin_comps.keys())):
        oc = orig_comps[cid]
        tc = twin_comps[cid]
        if oc.position != tc.position:
            layout_ok = False
            errors.append(
                f"layout_invariance: component {cid} moved from {oc.position} to {tc.position}"
            )
        if oc.component_type != tc.component_type:
            sem_diffs += 1
            changed_targets.append(cid)
            errors.append(f"component_type_changed: {cid}")
        if oc.label != tc.label:
            sem_diffs += 1
            changed_targets.append(cid)
            errors.append(f"component_label_changed: {cid}")
        if oc.attributes != tc.attributes:
            sem_diffs += 1
            changed_targets.append(cid)
            errors.append(f"component_attributes_changed: {cid}")
        if oc.state != tc.state:
            sem_diffs += 1
            changed_targets.append(cid)

    orig_conns = {c.connection_id: c for c in orig_scene.connections}
    twin_conns = {c.connection_id: c for c in twin_scene.connections}
    if set(orig_conns.keys()) != set(twin_conns.keys()):
        layout_ok = False
        errors.append("connection_id_set_changed")
        sem_diffs += 1

    for eid in sorted(set(orig_conns.keys()) & set(twin_conns.keys())):
        oe = orig_conns[eid]
        te = twin_conns[eid]
        if oe.role != te.role or oe.state != te.state or oe.attributes != te.attributes:
            sem_diffs += 1
            changed_targets.append(eid)
        if oe.source_id != te.source_id or oe.target_id != te.target_id:
            if (
                operator == InterventionOperator.DIRECTION_REVERSAL
                and eid == target_id
                and oe.source_id == te.target_id
                and oe.target_id == te.source_id
            ):
                sem_diffs += 1
                changed_targets.append(eid)
                if te.geometry != list(reversed(oe.geometry)):
                    layout_ok = False
                    errors.append(f"layout_invariance: reversed connection {eid} altered polyline")
            else:
                sem_diffs += 1
                changed_targets.append(eid)
                errors.append(f"unexpected_connection_endpoint_change: {eid}")
        elif oe.geometry != te.geometry:
            layout_ok = False
            errors.append(f"layout_invariance: connection {eid} geometry changed")

    # Enforce category-specific semantic difference invariants
    if pair_category == PairCategory.APPEARANCE_ONLY:
        if sem_diffs != 0:
            errors.append(
                f"appearance_semantic_violation: expected 0 semantic diffs, found {sem_diffs}"
            )
    else:
        if sem_diffs != 1:
            errors.append(
                f"semantic_diff_count_violation: expected exactly 1 semantic diff, "
                f"found {sem_diffs}"
            )
        if target_id is None or changed_targets != [target_id]:
            errors.append(
                f"target_mismatch: expected changed_targets={[target_id]}, got {changed_targets}"
            )

    return SemanticDiffReport(
        semantic_difference_count=sem_diffs,
        layout_invariance_verified=layout_ok,
        changed_targets=changed_targets,
        errors=errors,
    )
