"""Integration tests for CLI commands and FastAPI health endpoint."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from flowtrace import __version__
from flowtrace.api.app import create_app
from flowtrace.cli import app as cli_app
from flowtrace.config import load_config

runner = CliRunner()


def test_cli_help_and_version() -> None:
    help_result = runner.invoke(cli_app, ["--help"])
    assert help_result.exit_code == 0
    assert "doctor" in help_result.stdout
    assert "config" in help_result.stdout
    assert "version" in help_result.stdout

    ver_result = runner.invoke(cli_app, ["version"])
    assert ver_result.exit_code == 0
    assert __version__ in ver_result.stdout


def test_cli_doctor_reports_real_environment_without_leaking_secrets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_sentinel = "sk-test-secret-never-print-this"
    monkeypatch.setenv("OPENAI_API_KEY", secret_sentinel)

    result = runner.invoke(cli_app, ["doctor", "--json"])
    assert result.exit_code == 0
    assert secret_sentinel not in result.stdout

    payload = json.loads(result.stdout)
    assert payload["flowtrace_version"] == __version__
    assert payload["core_dependencies"]["pydantic"]["installed"] is True
    assert payload["core_dependencies"]["networkx"]["installed"] is True
    assert payload["api_credentials_configured"]["OPENAI_API_KEY"] is True
    assert payload["config"]["valid"] is True


def test_cli_config_command_valid_and_invalid(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_sentinel = "AIza-secret-sentinel-value"
    monkeypatch.setenv("GEMINI_API_KEY", secret_sentinel)

    ok_result = runner.invoke(cli_app, ["config"])
    assert ok_result.exit_code == 0
    assert secret_sentinel not in ok_result.stdout
    parsed = json.loads(ok_result.stdout)
    assert parsed["seed"]["default_seed"] == 42

    bad_file = tmp_path / "missing.yaml"
    err_result = runner.invoke(cli_app, ["config", "--config", str(bad_file)])
    assert err_result.exit_code == 1


def test_api_health_endpoint() -> None:
    cfg = load_config(env={"FLOWTRACE_ENV": "test"})
    fastapi_app = create_app(config=cfg)
    client = TestClient(fastapi_app)

    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "flowtrace-api"
    assert body["version"] == __version__
    assert body["environment"] == "test"
    assert body["phase"] == "phase-01-foundation"
    assert "timestamp_utc" in body


def test_cli_reproduce_quick_profile_offline(tmp_path: Path) -> None:
    out_dir = tmp_path / "repro_quick"
    res = runner.invoke(
        cli_app,
        ["reproduce", "--profile", "quick", "--output", str(out_dir), "--no-mock"],
    )
    assert res.exit_code == 0, res.stdout
    summary_path = out_dir / "reproduction_summary.json"
    assert summary_path.is_file()
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["profile"] == "quick"
    assert summary["scenes"]["accepted"] == 12
    assert summary["benchmark"]["valid_tasks"] == 60
    assert summary["benchmark"]["validation_passed"] is True
    assert summary["twins"]["valid_pairs"] == 20
    assert summary["twins"]["validation_passed"] is True
    assert summary["mutation_lab"]["mutation_score"] == 1.0
