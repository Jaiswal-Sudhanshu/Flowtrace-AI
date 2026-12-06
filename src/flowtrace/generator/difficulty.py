"""Difficulty profiles and structural complexity targets for scene generation."""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DifficultyProfile:
    """Configurable structural targets for a benchmark difficulty level (1-5)."""

    level: int
    min_components: int
    max_components: int
    min_sources: int
    max_sources: int
    min_destinations: int
    max_destinations: int
    allow_check_valves: bool
    allow_filters: bool
    allow_bypasses: bool
    allow_cycles: bool
    closed_valve_prob: float
    off_pump_prob: float
    blocked_prob: float


DIFFICULTY_PROFILES: dict[int, DifficultyProfile] = {
    1: DifficultyProfile(
        level=1,
        min_components=4,
        max_components=7,
        min_sources=1,
        max_sources=2,
        min_destinations=1,
        max_destinations=2,
        allow_check_valves=False,
        allow_filters=False,
        allow_bypasses=True,
        allow_cycles=True,
        closed_valve_prob=0.25,
        off_pump_prob=0.15,
        blocked_prob=0.0,
    ),
    2: DifficultyProfile(
        level=2,
        min_components=8,
        max_components=12,
        min_sources=1,
        max_sources=2,
        min_destinations=1,
        max_destinations=3,
        allow_check_valves=True,
        allow_filters=True,
        allow_bypasses=True,
        allow_cycles=True,
        closed_valve_prob=0.30,
        off_pump_prob=0.25,
        blocked_prob=0.10,
    ),
    3: DifficultyProfile(
        level=3,
        min_components=13,
        max_components=20,
        min_sources=1,
        max_sources=3,
        min_destinations=1,
        max_destinations=3,
        allow_check_valves=True,
        allow_filters=True,
        allow_bypasses=True,
        allow_cycles=True,
        closed_valve_prob=0.35,
        off_pump_prob=0.25,
        blocked_prob=0.15,
    ),
    4: DifficultyProfile(
        level=4,
        min_components=21,
        max_components=30,
        min_sources=2,
        max_sources=4,
        min_destinations=2,
        max_destinations=4,
        allow_check_valves=True,
        allow_filters=True,
        allow_bypasses=True,
        allow_cycles=True,
        closed_valve_prob=0.35,
        off_pump_prob=0.30,
        blocked_prob=0.18,
    ),
    5: DifficultyProfile(
        level=5,
        min_components=31,
        max_components=45,
        min_sources=2,
        max_sources=4,
        min_destinations=2,
        max_destinations=5,
        allow_check_valves=True,
        allow_filters=True,
        allow_bypasses=True,
        allow_cycles=True,
        closed_valve_prob=0.38,
        off_pump_prob=0.30,
        blocked_prob=0.20,
    ),
}


def get_difficulty_profile(level: int) -> DifficultyProfile:
    """Return the DifficultyProfile for a level in 1..5."""
    if level not in DIFFICULTY_PROFILES:
        raise ValueError(f"Difficulty level must be between 1 and 5, got {level!r}.")
    return DIFFICULTY_PROFILES[level]


def resolve_difficulty_schedule(
    count: int,
    difficulty: str | int,
    rng: random.Random,
) -> list[int]:
    """Build a balanced, deterministically shuffled sequence of difficulty levels."""
    if isinstance(difficulty, str):
        normalized = difficulty.strip().lower()
        if normalized == "mixed":
            levels = [(i % 5) + 1 for i in range(count)]
            rng.shuffle(levels)
            return levels
        try:
            level_int = int(normalized)
        except ValueError as exc:
            raise ValueError(
                f"Difficulty must be '1'..'5' or 'mixed', got {difficulty!r}."
            ) from exc
    else:
        level_int = difficulty

    get_difficulty_profile(level_int)
    return [level_int] * count
