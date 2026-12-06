"""Deterministic seed derivation and isolated RNG factories.

All randomness in FlowTrace AI must flow through explicit, locally-scoped RNG
instances derived from a root seed. Global RNG state (`random.seed`,
`np.random.seed`) must never be mutated.
"""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass

import numpy as np

DEFAULT_SEED_SALT = "flowtrace-v1"


def validate_seed(seed: int) -> int:
    """Validate that a seed is a non-negative integer (excluding booleans)."""
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError(f"Seed must be a non-negative integer, got {seed!r}.")
    return seed


def derive_seed(base_seed: int, *namespaces: str | int, salt: str = DEFAULT_SEED_SALT) -> int:
    """Deterministically derive a 64-bit unsigned integer seed from a base seed and namespaces.

    Uses SHA-256 so derived seeds are reproducible across platforms, Python versions,
    and PYTHONHASHSEED values.
    """
    validate_seed(base_seed)
    if not salt:
        raise ValueError("Seed salt must be a non-empty string.")
    parts = [salt, str(base_seed), *(str(ns) for ns in namespaces)]
    digest = hashlib.sha256(":".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False)


@dataclass(frozen=True, slots=True)
class SeedContext:
    """Immutable seed context for creating isolated Python and NumPy RNGs."""

    base_seed: int
    salt: str = DEFAULT_SEED_SALT

    def __post_init__(self) -> None:
        validate_seed(self.base_seed)
        if not self.salt:
            raise ValueError("Seed salt must be a non-empty string.")

    def derive(self, *namespaces: str | int) -> int:
        """Derive a child integer seed for the given namespace path."""
        return derive_seed(self.base_seed, *namespaces, salt=self.salt)

    def child(self, *namespaces: str | int) -> SeedContext:
        """Create a child SeedContext scoped to the given namespaces."""
        return SeedContext(base_seed=self.derive(*namespaces), salt=self.salt)

    def python_rng(self, *namespaces: str | int) -> random.Random:
        """Return an isolated `random.Random` instance."""
        seed = self.derive(*namespaces) if namespaces else self.base_seed
        return random.Random(seed)

    def numpy_rng(self, *namespaces: str | int) -> np.random.Generator:
        """Return an isolated `numpy.random.Generator` (PCG64) instance."""
        seed = self.derive(*namespaces) if namespaces else self.base_seed
        return np.random.default_rng(seed)
