"""Contact sheet generator for visual inspection of rendered FlowTrace scenes."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


def build_contact_sheet(
    entries: list[tuple[str, Path]],
    output_path: Path,
    *,
    columns: int = 3,
    thumb_width: int = 480,
    thumb_height: int = 300,
) -> Path:
    """Create a labeled grid contact sheet PNG from representative scene PNGs."""
    if not entries:
        raise ValueError("Cannot build a contact sheet from an empty entry list.")
    if columns <= 0:
        raise ValueError(f"columns must be positive, got {columns}.")

    rows = (len(entries) + columns - 1) // columns
    pad = 18
    caption_h = 28
    cell_w = thumb_width + pad
    cell_h = thumb_height + caption_h + pad

    sheet_w = columns * cell_w + pad
    sheet_h = rows * cell_h + pad
    sheet = Image.new("RGB", (sheet_w, sheet_h), color=(241, 245, 249))
    draw = ImageDraw.Draw(sheet)

    for idx, (caption, img_path) in enumerate(entries):
        row = idx // columns
        col = idx % columns
        x0 = pad + col * cell_w
        y0 = pad + row * cell_h

        with Image.open(img_path) as src_img:
            rgb = src_img.convert("RGB")
            fitted = ImageOps.contain(rgb, (thumb_width, thumb_height))
            card = Image.new("RGB", (thumb_width, thumb_height), color=(255, 255, 255))
            offset_x = (thumb_width - fitted.width) // 2
            offset_y = (thumb_height - fitted.height) // 2
            card.paste(fitted, (offset_x, offset_y))

        sheet.paste(card, (x0, y0))
        draw.rectangle(
            [x0, y0, x0 + thumb_width - 1, y0 + thumb_height - 1],
            outline=(148, 163, 184),
            width=1,
        )
        draw.text((x0 + 4, y0 + thumb_height + 6), caption, fill=(15, 23, 42))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, format="PNG")
    return output_path
