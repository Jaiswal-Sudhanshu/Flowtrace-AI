"""Cross-platform SVG-to-PNG rasterization using resvg-py and Pillow verification."""

from __future__ import annotations

import io

import resvg_py
from PIL import Image


class RenderingError(RuntimeError):
    """Raised when SVG rasterization to PNG fails."""


def rasterize_svg_to_png(
    svg_text: str,
    *,
    width: int | None = None,
) -> tuple[bytes, int, int]:
    """Rasterize an SVG XML string into PNG bytes and return `(png_bytes, width, height)`."""
    if not svg_text.strip():
        raise RenderingError("Cannot rasterize an empty SVG string.")

    try:
        kwargs: dict[str, object] = {
            "svg_string": svg_text,
            "shape_rendering": "geometric_precision",
            "text_rendering": "geometric_precision",
        }
        if width is not None:
            if width <= 0:
                raise RenderingError(f"Target PNG width must be positive, got {width}.")
            kwargs["width"] = width
        png_bytes = resvg_py.svg_to_bytes(**kwargs)
    except Exception as exc:
        if isinstance(exc, RenderingError):
            raise
        raise RenderingError(f"resvg_py failed to rasterize SVG: {exc}") from exc

    try:
        with Image.open(io.BytesIO(png_bytes)) as img:
            img.verify()
        with Image.open(io.BytesIO(png_bytes)) as img_loaded:
            w, h = img_loaded.size
    except Exception as exc:
        raise RenderingError(f"Rasterized PNG failed Pillow decoding: {exc}") from exc

    return png_bytes, w, h
