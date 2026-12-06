"""Unit tests for deterministic seed derivation and RNG isolation."""

from __future__ import annotations

import random

import pytest

from flowtrace.seed import SeedContext, derive_seed, validate_seed


def test_derive_seed_is_deterministic_and_namespace_sensitive() -> None:
    s1 = derive_seed(42, "scene", 1)
    s2 = derive_seed(42, "scene", 1)
    s3 = derive_seed(42, "scene", 2)
    s4 = derive_seed(43, "scene", 1)

    assert s1 == s2
    assert s1 != s3
    assert s1 != s4
    assert isinstance(s1, int)
    assert s1 >= 0


def test_seed_context_produces_reproducible_rngs_without_global_mutation() -> None:
    random.seed(99999)
    before_global_state = random.getstate()

    ctx_a = SeedContext(base_seed=12345)
    ctx_b = SeedContext(base_seed=12345)

    py_seq_a = [ctx_a.python_rng("layout", 0).randint(0, 1000) for _ in range(5)]
    py_seq_b = [ctx_b.python_rng("layout", 0).randint(0, 1000) for _ in range(5)]
    assert py_seq_a == py_seq_b

    np_seq_a = ctx_a.numpy_rng("layout", 0).integers(0, 1000, size=5).tolist()
    np_seq_b = ctx_b.numpy_rng("layout", 0).integers(0, 1000, size=5).tolist()
    assert np_seq_a == np_seq_b

    # Global random state must remain untouched.
    assert random.getstate() == before_global_state


@pytest.mark.parametrize("bad_seed", [-1, -100, True, False, "42"])
def test_invalid_seed_rejected(bad_seed: object) -> None:
    with pytest.raises(ValueError, match="non-negative integer"):
        validate_seed(bad_seed)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        SeedContext(base_seed=bad_seed)  # type: ignore[arg-type]
