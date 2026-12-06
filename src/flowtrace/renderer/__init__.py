"""SVG and PNG rendering package for FlowTrace AI."""

from flowtrace.renderer.contact_sheet import build_contact_sheet
from flowtrace.renderer.raster import RenderingError, rasterize_svg_to_png
from flowtrace.renderer.svg import render_scene_svg
from flowtrace.renderer.themes import THEMES, RenderStyleOptions, ThemePalette, get_theme_palette

__all__ = [
    "THEMES",
    "RenderStyleOptions",
    "RenderingError",
    "ThemePalette",
    "build_contact_sheet",
    "get_theme_palette",
    "rasterize_svg_to_png",
    "render_scene_svg",
]
