"""Deterministic visual themes for FlowTrace industrial schematics."""

from __future__ import annotations

from dataclasses import dataclass

from flowtrace.schemas.generation import VisualTheme


@dataclass(frozen=True, slots=True)
class RenderStyleOptions:
    """Controlled appearance perturbations preserving layout and semantic meaning."""

    pipe_stroke_width: float = 2.6
    font_size: float = 10.5
    grid_opacity: float = 0.55


@dataclass(frozen=True, slots=True)
class ThemePalette:
    """Color and styling tokens for an SVG schematic theme."""

    name: VisualTheme
    background: str
    panel_fill: str
    grid_line: str
    border_stroke: str
    pipe_stroke: str
    bypass_stroke: str
    symbol_stroke: str
    symbol_fill: str
    tank_liquid_fill: str
    active_accent: str
    inactive_accent: str
    closed_fill: str
    text_primary: str
    text_muted: str
    badge_bg: str
    legend_bg: str
    arrow_fill: str


THEMES: dict[VisualTheme, ThemePalette] = {
    VisualTheme.ENGINEERING: ThemePalette(
        name=VisualTheme.ENGINEERING,
        background="#F8FAFC",
        panel_fill="#FFFFFF",
        grid_line="#E2E8F0",
        border_stroke="#94A3B8",
        pipe_stroke="#1E293B",
        bypass_stroke="#475569",
        symbol_stroke="#0F172A",
        symbol_fill="#FFFFFF",
        tank_liquid_fill="#DBEAFE",
        active_accent="#0F766E",
        inactive_accent="#B91C1C",
        closed_fill="#DC2626",
        text_primary="#0F172A",
        text_muted="#475569",
        badge_bg="#F1F5F9",
        legend_bg="#F1F5F9",
        arrow_fill="#1E293B",
    ),
    VisualTheme.MONOCHROME: ThemePalette(
        name=VisualTheme.MONOCHROME,
        background="#FFFFFF",
        panel_fill="#FFFFFF",
        grid_line="#E5E7EB",
        border_stroke="#374151",
        pipe_stroke="#111827",
        bypass_stroke="#374151",
        symbol_stroke="#111827",
        symbol_fill="#FFFFFF",
        tank_liquid_fill="#E5E7EB",
        active_accent="#111827",
        inactive_accent="#111827",
        closed_fill="#111827",
        text_primary="#111827",
        text_muted="#374151",
        badge_bg="#F3F4F6",
        legend_bg="#F9FAFB",
        arrow_fill="#111827",
    ),
    VisualTheme.BLUEPRINT: ThemePalette(
        name=VisualTheme.BLUEPRINT,
        background="#0B1F3A",
        panel_fill="#0E2749",
        grid_line="#173A69",
        border_stroke="#60A5FA",
        pipe_stroke="#E2E8F0",
        bypass_stroke="#93C5FD",
        symbol_stroke="#F8FAFC",
        symbol_fill="#0B1F3A",
        tank_liquid_fill="#1E4B85",
        active_accent="#38BDF8",
        inactive_accent="#F59E0B",
        closed_fill="#F59E0B",
        text_primary="#F8FAFC",
        text_muted="#BAE6FD",
        badge_bg="#13345F",
        legend_bg="#102C52",
        arrow_fill="#E2E8F0",
    ),
}


def get_theme_palette(theme: VisualTheme) -> ThemePalette:
    """Return the ThemePalette for a supported VisualTheme."""
    if theme not in THEMES:
        raise ValueError(f"Unsupported visual theme: {theme!r}.")
    return THEMES[theme]
