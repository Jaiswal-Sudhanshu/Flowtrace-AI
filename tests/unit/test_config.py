"""Unit tests for configuration loading, validation, and secret protection."""

from __future__ import annotations

from pathlib import Path

import pytest

from flowtrace.config import ConfigError, get_provider_credential_status, load_config


def test_load_default_config_and_env_overrides() -> None:
    cfg = load_config(
        env={
            "FLOWTRACE_ENV": "test",
            "FLOWTRACE_DEFAULT_SEED": "777",
            "FLOWTRACE_API_PORT": "9001",
            "GEMINI_API_KEY": "super-secret-do-not-leak",
        }
    )
    assert cfg.environment == "test"
    assert cfg.seed.default_seed == 777
    assert cfg.api.port == 9001

    safe_json = cfg.model_dump_json()
    assert "super-secret-do-not-leak" not in safe_json

    cred_status = get_provider_credential_status(
        env={"GEMINI_API_KEY": "super-secret-do-not-leak", "OPENAI_API_KEY": ""}
    )
    assert cred_status == {
        "google_gemini": True,
        "openai": False,
        "anthropic": False,
    }


def test_missing_explicit_config_rejected(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.yaml"
    with pytest.raises(ConfigError, match="not found"):
        load_config(missing, env={})


def test_malformed_yaml_rejected(tmp_path: Path) -> None:
    bad_yaml = tmp_path / "bad.yaml"
    bad_yaml.write_text("seed: [unclosed", encoding="utf-8")
    with pytest.raises(ConfigError, match="Invalid YAML"):
        load_config(bad_yaml, env={})


def test_invalid_schema_and_unknown_keys_rejected(tmp_path: Path) -> None:
    unknown_key_cfg = tmp_path / "unknown.yaml"
    unknown_key_cfg.write_text("unexpected_field: 123\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="validation failed"):
        load_config(unknown_key_cfg, env={})

    invalid_port_cfg = tmp_path / "bad_port.yaml"
    invalid_port_cfg.write_text("api:\n  port: 70000\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="validation failed"):
        load_config(invalid_port_cfg, env={})

    negative_seed_cfg = tmp_path / "bad_seed.yaml"
    negative_seed_cfg.write_text("seed:\n  default_seed: -5\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="validation failed"):
        load_config(negative_seed_cfg, env={})


def test_invalid_env_override_rejected() -> None:
    with pytest.raises(ConfigError, match="FLOWTRACE_API_PORT"):
        load_config(env={"FLOWTRACE_API_PORT": "not-an-int"})
