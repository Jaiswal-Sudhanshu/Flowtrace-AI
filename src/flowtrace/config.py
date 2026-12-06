"""Configuration schemas, YAML loading, and secret-safe inspection."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import dotenv
import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from flowtrace.schemas.task import TaskFamily
from flowtrace.seed import DEFAULT_SEED_SALT

DEFAULT_CONFIG_PATH = Path("configs/default.yaml")
PROVIDER_ENV_VARS: dict[str, str] = {
    "google_gemini": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}


class ConfigError(ValueError):
    """Raised when configuration cannot be loaded or fails validation."""


class SeedConfig(BaseModel):
    """Seed configuration for reproducible generation and evaluation."""

    model_config = ConfigDict(extra="forbid")

    default_seed: int = Field(default=42, ge=0)
    salt: str = Field(default=DEFAULT_SEED_SALT, min_length=1)


class PathsConfig(BaseModel):
    """Filesystem paths used by FlowTrace AI."""

    model_config = ConfigDict(extra="forbid")

    datasets_dir: Path = Path("datasets")
    experiments_dir: Path = Path("experiments")
    reports_dir: Path = Path("reports")
    sqlite_path: Path = Path("experiments/flowtrace.db")


class APIConfig(BaseModel):
    """FastAPI server settings."""

    model_config = ConfigDict(extra="forbid")

    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=8000, ge=1, le=65535)


class BenchmarkConfig(BaseModel):
    """Benchmark schema and supported task family configuration."""

    model_config = ConfigDict(extra="forbid")

    scene_schema_version: str = Field(default="1.0.0", min_length=1)
    task_schema_version: str = Field(default="1.0.0", min_length=1)
    supported_task_families: list[TaskFamily] = Field(
        default_factory=lambda: list(TaskFamily),
        min_length=1,
    )

    @field_validator("supported_task_families")
    @classmethod
    def _ensure_unique_families(cls, families: list[TaskFamily]) -> list[TaskFamily]:
        if len(set(families)) != len(families):
            raise ValueError("supported_task_families must not contain duplicates.")
        return families


class FlowTraceConfig(BaseModel):
    """Validated top-level configuration for FlowTrace AI."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="0.1.0", min_length=1)
    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    seed: SeedConfig = Field(default_factory=SeedConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    benchmark: BenchmarkConfig = Field(default_factory=BenchmarkConfig)

    def to_safe_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dict representation without secrets."""
        return self.model_dump(mode="json")


def get_provider_credential_status(
    env: dict[str, str] | None = None,
) -> dict[str, bool]:
    """Return boolean availability of provider API keys without reading/exposing values."""
    if env is None:
        env_file = Path(".env")
        if env_file.is_file():
            dotenv.load_dotenv(env_file, override=False)
        source: dict[str, str] | os._Environ[str] = os.environ
    else:
        source = env
    return {
        provider: bool(source.get(var_name, "").strip())
        for provider, var_name in PROVIDER_ENV_VARS.items()
    }


def _apply_env_overrides(raw: dict[str, Any], env: dict[str, str]) -> dict[str, Any]:
    """Apply supported FLOWTRACE_* environment variable overrides."""
    data = dict(raw)
    seed = dict(data.get("seed") or {})
    paths = dict(data.get("paths") or {})
    api = dict(data.get("api") or {})

    if val := env.get("FLOWTRACE_ENV"):
        data["environment"] = val
    if val := env.get("FLOWTRACE_LOG_LEVEL"):
        data["log_level"] = val.upper()
    if val := env.get("FLOWTRACE_DEFAULT_SEED"):
        try:
            seed["default_seed"] = int(val)
        except ValueError as exc:
            raise ConfigError(
                f"FLOWTRACE_DEFAULT_SEED must be an integer, got {val!r}."
            ) from exc
    if val := env.get("FLOWTRACE_DATA_DIR"):
        paths["datasets_dir"] = val
    if val := env.get("FLOWTRACE_EXPERIMENTS_DIR"):
        paths["experiments_dir"] = val
    if val := env.get("FLOWTRACE_REPORTS_DIR"):
        paths["reports_dir"] = val
    if val := env.get("FLOWTRACE_DB_PATH"):
        paths["sqlite_path"] = val
    if val := env.get("FLOWTRACE_API_HOST"):
        api["host"] = val
    if val := env.get("FLOWTRACE_API_PORT"):
        try:
            api["port"] = int(val)
        except ValueError as exc:
            raise ConfigError(
                f"FLOWTRACE_API_PORT must be an integer, got {val!r}."
            ) from exc

    if seed:
        data["seed"] = seed
    if paths:
        data["paths"] = paths
    if api:
        data["api"] = api
    return data


def load_config(
    config_path: Path | str | None = None,
    *,
    env: dict[str, str] | None = None,
) -> FlowTraceConfig:
    """Load and validate FlowTrace configuration from YAML and environment overrides.

    Args:
        config_path: Optional path to a YAML configuration file. If omitted, uses
            `FLOWTRACE_CONFIG` env var if set, otherwise `configs/default.yaml` when present.
        env: Optional environment mapping (defaults to `os.environ`).

    Raises:
        ConfigError: If an explicit config file is missing, YAML is invalid, or
            schema validation fails.
    """
    environ = dict(os.environ) if env is None else env
    explicit_path = config_path is not None or bool(environ.get("FLOWTRACE_CONFIG"))
    default_or_env = environ.get("FLOWTRACE_CONFIG", DEFAULT_CONFIG_PATH)
    resolved_path = Path(config_path if config_path is not None else default_or_env)

    raw_data: dict[str, Any] = {}
    if resolved_path.exists():
        try:
            loaded = yaml.safe_load(resolved_path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            raise ConfigError(f"Invalid YAML in config file {resolved_path}: {exc}") from exc
        if loaded is None:
            raw_data = {}
        elif isinstance(loaded, dict):
            raw_data = loaded
        else:
            raise ConfigError(
                f"Config file {resolved_path} must contain a mapping at the top level."
            )
    elif explicit_path:
        raise ConfigError(f"Configuration file not found: {resolved_path}")

    merged = _apply_env_overrides(raw_data, environ)
    try:
        return FlowTraceConfig.model_validate(merged)
    except ValidationError as exc:
        raise ConfigError(f"Configuration validation failed: {exc}") from exc
