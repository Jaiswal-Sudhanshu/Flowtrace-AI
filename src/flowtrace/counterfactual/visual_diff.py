"""Pixel-level visual difference verification and diff-mask generation."""

from __future__ import annotations

import io
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from flowtrace.generator.layout import HEADER_HEIGHT, component_body_rect, component_label_rect
from flowtrace.schemas.counterfactual import InterventionOperator, PairCategory, VisualDiffStats
from flowtrace.schemas.scene import SceneGraph

_PIXEL_DIFF_THRESHOLD = 8


def _compute_target_bbox(
    scene: SceneGraph,
    operator: InterventionOperator,
    target_id: str | None,
    img_w: int,
    img_h: int,
) -> tuple[int, int, int, int] | None:
    """Compute pixel bounding box around the intervened component or connection."""
    if target_id is None:
        return None
    canvas_w = float(scene.metadata.get("canvas_width", img_w))
    canvas_h = float(scene.metadata.get("canvas_height", img_h))
    sx = img_w / max(1.0, canvas_w)
    sy = img_h / max(1.0, canvas_h)

    if operator == InterventionOperator.DIRECTION_REVERSAL:
        conn = next((c for c in scene.connections if c.connection_id == target_id), None)
        if conn is None or not conn.geometry:
            return None
        xs = [p.x for p in conn.geometry]
        ys = [p.y for p in conn.geometry]
        pad = 24.0
        return (
            max(0, int((min(xs) - pad) * sx)),
            max(0, int((min(ys) - pad) * sy)),
            min(img_w, int((max(xs) + pad) * sx)),
            min(img_h, int((max(ys) + pad) * sy)),
        )

    cmap = scene.component_map()
    comp = cmap.get(target_id)
    if comp is None:
        return None
    b_rect = component_body_rect(comp, pad=18.0)
    lbl_rect = component_label_rect(comp, pad=16.0)
    x1 = max(0, int(min(b_rect.x1, lbl_rect.x1) * sx))
    y1 = max(0, int(min(b_rect.y1, lbl_rect.y1) * sy))
    x2 = min(img_w, int(max(b_rect.x2, lbl_rect.x2) * sx))
    y2 = min(img_h, int(max(b_rect.y2, lbl_rect.y2) * sy))
    return (x1, y1, x2, y2)


def compute_visual_diff(
    orig_scene: SceneGraph,
    orig_png_bytes: bytes,
    twin_png_bytes: bytes,
    *,
    pair_category: PairCategory,
    operator: InterventionOperator,
    target_id: str | None,
    mask_output_path: Path | None = None,
) -> tuple[VisualDiffStats, list[str]]:
    """Verify pixel-level visual changes between original and twin PNGs."""
    errors: list[str] = []
    with Image.open(io.BytesIO(orig_png_bytes)) as im_a:
        rgb_a = im_a.convert("RGB")
        w_a, h_a = rgb_a.size
        arr_a = np.asarray(rgb_a, dtype=np.int16)

    with Image.open(io.BytesIO(twin_png_bytes)) as im_b:
        rgb_b = im_b.convert("RGB")
        w_b, h_b = rgb_b.size
        arr_b = np.asarray(rgb_b, dtype=np.int16)

    dims_match = (w_a, h_a) == (w_b, h_b)
    if not dims_match:
        errors.append(f"image_dimensions_mismatch: {(w_a, h_a)} vs {(w_b, h_b)}")
        stats = VisualDiffStats(
            original_dimensions=(w_a, h_a),
            twin_dimensions=(w_b, h_b),
            dimensions_match=False,
            changed_pixel_count=0,
            total_pixel_count=max(1, w_a * h_a),
            changed_pixel_fraction=0.0,
            mean_abs_diff=0.0,
            diff_bbox=None,
            target_region_bbox=None,
            target_region_changed=False,
            unrelated_region_max_fraction=1.0,
        )
        return stats, errors

    abs_diff = np.abs(arr_a - arr_b)
    changed_mask = np.any(abs_diff > _PIXEL_DIFF_THRESHOLD, axis=-1)
    changed_count = int(np.count_nonzero(changed_mask))
    total_pixels = int(w_a * h_a)
    changed_frac = round(changed_count / max(1, total_pixels), 6)
    mean_diff = round(float(np.mean(abs_diff)), 4)

    diff_bbox: tuple[int, int, int, int] | None = None
    if changed_count > 0:
        ys, xs = np.nonzero(changed_mask)
        diff_bbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    else:
        errors.append("unchanged_image: zero pixel difference between original and twin")

    target_bbox = _compute_target_bbox(orig_scene, operator, target_id, w_a, h_a)
    target_changed = False
    unrelated_frac = 0.0

    if target_bbox is not None:
        tx1, ty1, tx2, ty2 = target_bbox
        target_slice = changed_mask[ty1:ty2, tx1:tx2]
        target_changed = int(np.count_nonzero(target_slice)) > 0

        # Ignore top header bar where SCENE_<hash> identifier text changes when scene_id updates
        canvas_h = float(orig_scene.metadata.get("canvas_height", h_a))
        header_cut = int(HEADER_HEIGHT * (h_a / max(1.0, canvas_h)))
        unrelated_mask = changed_mask.copy()
        unrelated_mask[:header_cut, :] = False
        unrelated_mask[ty1:ty2, tx1:tx2] = False
        unrelated_changed = int(np.count_nonzero(unrelated_mask))
        unrelated_frac = round(unrelated_changed / max(1, total_pixels), 6)

        if pair_category != PairCategory.APPEARANCE_ONLY:
            if not target_changed:
                errors.append(
                    f"target_region_unchanged: no visual change detected in "
                    f"{target_id} bbox {target_bbox}"
                )
            if unrelated_frac > 0.002:
                errors.append(
                    f"unintended_visual_diff: "
                    f"unrelated_region_fraction={unrelated_frac:.6f} > 0.002"
                )
    else:
        target_changed = changed_count > 0

    mask_rel: str | None = None
    if mask_output_path is not None and dims_match:
        mask_output_path.parent.mkdir(parents=True, exist_ok=True)
        overlay = (arr_a.astype(np.float32) * 0.45 + 140.0 * 0.55).clip(0, 255).astype(np.uint8)
        overlay[changed_mask] = np.array([220, 38, 38], dtype=np.uint8)
        mask_img = Image.fromarray(overlay, mode="RGB")
        if target_bbox is not None:
            draw = ImageDraw.Draw(mask_img)
            draw.rectangle(list(target_bbox), outline=(22, 163, 74), width=2)
        mask_img.save(mask_output_path, format="PNG")
        mask_rel = mask_output_path.name

    stats = VisualDiffStats(
        original_dimensions=(w_a, h_a),
        twin_dimensions=(w_b, h_b),
        dimensions_match=True,
        changed_pixel_count=changed_count,
        total_pixel_count=total_pixels,
        changed_pixel_fraction=changed_frac,
        mean_abs_diff=mean_diff,
        diff_bbox=diff_bbox,
        target_region_bbox=target_bbox,
        target_region_changed=target_changed,
        unrelated_region_max_fraction=unrelated_frac,
        mask_path=mask_rel,
    )
    return stats, errors
