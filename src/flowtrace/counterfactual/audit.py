"""Internal human audit gallery generator (HTML and Markdown) for twin pairs."""

from __future__ import annotations

import html
from pathlib import Path

from flowtrace.schemas.counterfactual import CounterfactualPairRecord, PairCategory


def write_twin_audit_gallery(
    pairs: list[CounterfactualPairRecord],
    output_dir: Path,
    *,
    dataset_id: str,
    max_items: int = 15,
) -> tuple[Path, Path]:
    """Generate internal audit Markdown and HTML gallery showcasing representative twin pairs."""
    audit_dir = output_dir / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)

    # Select representative pairs covering all 3 categories and diverse operators
    selected: list[CounterfactualPairRecord] = []
    seen_ids: set[str] = set()
    by_cat: dict[PairCategory, list[CounterfactualPairRecord]] = {
        cat: [p for p in pairs if p.pair_category == cat] for cat in PairCategory
    }
    quotas = {
        PairCategory.ANSWER_CHANGING_SEMANTIC: max(6, max_items // 2),
        PairCategory.ANSWER_PRESERVING_SEMANTIC: max(3, max_items // 4),
        PairCategory.APPEARANCE_ONLY: max(3, max_items // 4),
    }

    for cat in (
        PairCategory.ANSWER_CHANGING_SEMANTIC,
        PairCategory.ANSWER_PRESERVING_SEMANTIC,
        PairCategory.APPEARANCE_ONLY,
    ):
        used_ops: set[str] = set()
        # First pass: pick one per distinct operator within category
        for p in by_cat[cat]:
            if len([s for s in selected if s.pair_category == cat]) >= quotas[cat]:
                break
            if p.intervention_operator.value not in used_ops and p.pair_id not in seen_ids:
                selected.append(p)
                seen_ids.add(p.pair_id)
                used_ops.add(p.intervention_operator.value)
        # Second pass: fill up to quota
        for p in by_cat[cat]:
            if len([s for s in selected if s.pair_category == cat]) >= quotas[cat]:
                break
            if p.pair_id not in seen_ids:
                selected.append(p)
                seen_ids.add(p.pair_id)

    selected = selected[:max_items]

    md_lines = [
        "# FlowTrace AI — Phase 04 Counterfactual Twin Audit Report (INTERNAL ONLY)",
        "",
        "> **WARNING — INTERNAL AUDIT ARTIFACT ONLY**: This report contains ground-truth answers, "
        "pair categories, and intervention metadata. Never expose to evaluated models.",
        "",
        f"- **Dataset ID**: `{dataset_id}`",
        f"- **Total Accepted Pairs**: `{len(pairs)}` (all passed automated dual-solver, semantic, "
        "layout, and visual diff validation)",
        f"- **Gallery Sample Size**: `{len(selected)}` pairs spanning all three categories",
        "",
        (
            "| # | Pair ID | Category | Operator | Target | Diff | Question | "
            "Original Answer | Twin Answer | Sem Diff | Changed Px | Mask |"
        ),
        "| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :---: | :---: | :--- |",
    ]

    html_cards: list[str] = []
    for idx, p in enumerate(selected, start=1):
        mask_rel = f"masks/{p.visual_diff.mask_path}" if p.visual_diff.mask_path else None
        mask_md = f"[mask]({mask_rel})" if mask_rel else "—"
        md_lines.append(
            f"| {idx} | `{p.pair_id}` | `{p.pair_category.value}` | "
            f"`{p.intervention_operator.value}` | "
            f"`{p.target_id or 'global'}` | L{p.scene_difficulty} | {p.question} | "
            f"`{p.original_reference_answer}` | `{p.twin_reference_answer}` | "
            f"{p.semantic_difference_count} | {p.visual_diff.changed_pixel_count} | {mask_md} |"
        )

        orig_img_rel = f"../{p.original_image_path}"
        twin_img_rel = f"../{p.twin_image_path}"
        mask_img_html = (
            f'<div class="img-box"><div class="img-title">Visual Diff Mask</div>'
            f'<img src="{html.escape(mask_rel)}" alt="Diff mask"/></div>'
            if mask_rel
            else ""
        )
        solver_ok = (
            p.primary_solver_original.success
            and p.secondary_solver_original.success
            and p.primary_solver_twin.success
            and p.secondary_solver_twin.success
        )
        html_cards.append(
            f'<section class="card">'
            f'<div class="meta"><b>#{idx} {html.escape(p.pair_id)}</b> &middot; '
            f'<span class="badge">{html.escape(p.pair_category.value)}</span> &middot; '
            f"Operator: <code>{html.escape(p.intervention_operator.value)}</code> &middot; "
            f"Target: <code>{html.escape(str(p.target_id or 'global'))}</code> "
            f"(<code>{html.escape(str(p.original_value))}</code> &rarr; "
            f"<code>{html.escape(str(p.modified_value))}</code>) &middot; "
            f"Difficulty L{p.scene_difficulty}</div>"
            f'<p class="question"><b>Q:</b> {html.escape(p.question)}</p>'
            f'<p class="answers"><b>Original Answer:</b> '
            f"<code>{html.escape(str(p.original_reference_answer))}</code> "
            f"&nbsp;|&nbsp; <b>Twin Answer:</b> "
            f"<code>{html.escape(str(p.twin_reference_answer))}</code> "
            f"&nbsp;|&nbsp; <b>Relationship:</b> "
            f"{html.escape(p.verified_answer_relationship.value)} "
            f"&nbsp;|&nbsp; <b>Sem Diff:</b> {p.semantic_difference_count} "
            f"&nbsp;|&nbsp; <b>Layout Invariant:</b> {p.layout_invariance_verified} "
            f"&nbsp;|&nbsp; <b>Solvers Agree:</b> {solver_ok} "
            f"&nbsp;|&nbsp; <b>Changed Pixels:</b> {p.visual_diff.changed_pixel_count} "
            f"({p.visual_diff.changed_pixel_fraction:.4%})</p>"
            f'<div class="grid">'
            f'<div class="img-box"><div class="img-title">Original '
            f"({html.escape(p.original_scene_id)})</div>"
            f'<img src="{html.escape(orig_img_rel)}" alt="Original diagram"/></div>'
            f'<div class="img-box"><div class="img-title">Twin '
            f"({html.escape(p.twin_scene_id)})</div>"
            f'<img src="{html.escape(twin_img_rel)}" alt="Twin diagram"/></div>'
            f"{mask_img_html}"
            f"</div></section>"
        )

    md_path = audit_dir / "audit_report.md"
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    html_doc = (
        "<!DOCTYPE html>\n<html lang='en'>\n<head>\n<meta charset='utf-8'/>\n"
        f"<title>FlowTrace AI — Counterfactual Twin Audit ({html.escape(dataset_id)})</title>\n"
        "<style>"
        "body{font-family:system-ui,-apple-system,sans-serif;background:#f8fafc;"
        "color:#0f172a;margin:24px;}"
        ".banner{background:#fef2f2;border:1px solid #fecaca;padding:12px 16px;"
        "border-radius:8px;margin-bottom:20px;}"
        ".card{background:#fff;border:1px solid #cbd5e1;border-radius:8px;"
        "padding:16px;margin-bottom:20px;}"
        ".meta{font-size:13px;color:#334155;margin-bottom:8px;}"
        ".badge{background:#e2e8f0;padding:2px 8px;border-radius:4px;font-weight:600;}"
        ".question{font-size:15px;margin:6px 0;}"
        ".answers{font-size:13px;color:#1e293b;margin:6px 0 12px 0;}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;}"
        ".img-box{border:1px solid #e2e8f0;border-radius:6px;padding:8px;background:#f8fafc;}"
        ".img-title{font-size:12px;font-weight:600;color:#475569;margin-bottom:6px;}"
        "img{width:100%;height:auto;display:block;border-radius:4px;}"
        "</style>\n</head>\n<body>\n"
        "<h1>FlowTrace AI — Phase 04 Counterfactual Twin Audit Gallery</h1>\n"
        "<div class='banner'><b>INTERNAL AUDIT ARTIFACT ONLY</b> — Do not expose pair metadata, "
        f"interventions, or ground-truth answers to evaluated models. Dataset ID: "
        f"<code>{html.escape(dataset_id)}</code></div>\n"
        + "\n".join(html_cards)
        + "\n</body>\n</html>\n"
    )
    html_path = audit_dir / "gallery.html"
    html_path.write_text(html_doc, encoding="utf-8")
    return md_path, html_path
