"""Integration tests for Phase 06 reports, CLI commands, and read-only FastAPI endpoints."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
from typer.testing import CliRunner

from flowtrace.api.app import create_app
from flowtrace.cli import app as cli_app
from flowtrace.config import load_config
from flowtrace.evaluation.providers import MockProvider
from flowtrace.evaluation.reports import generate_experiment_report
from flowtrace.evaluation.runner import run_evaluation
from flowtrace.evaluation.sampler import sample_twin_pairs
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.schemas.evaluation import BudgetConfig, ModeSelection

runner = CliRunner()


def test_cli_providers_and_mock_evaluate_pipeline(tmp_path: Path) -> None:
    # 1. providers command (boolean credentials only)
    prov_res = runner.invoke(cli_app, ["providers", "--json"])
    assert prov_res.exit_code == 0
    prov_list = json.loads(prov_res.stdout)
    names = {p["provider"] for p in prov_list}
    assert names == {"anthropic", "gemini", "openai", "mock"}

    db_path = tmp_path / "phase06.db"
    # 2. evaluate dry-run on Phase 03 benchmark
    dry_res = runner.invoke(
        cli_app,
        [
            "evaluate",
            "--dataset",
            "datasets/phase03_benchmark",
            "--provider",
            "anthropic",
            "--model",
            "claude-sonnet-4-20250514",
            "--count",
            "5",
            "--mode",
            "both",
            "--max-requests",
            "20",
            "--db",
            str(db_path),
            "--dry-run",
        ],
    )
    assert dry_res.exit_code == 0
    assert "[DRY-RUN]" in dry_res.stdout
    assert '"planned_api_calls": 10' in dry_res.stdout

    # 3. Run mock evaluate + experiments + report via CLI
    eval_res = runner.invoke(
        cli_app,
        [
            "evaluate",
            "--dataset",
            "datasets/phase03_benchmark",
            "--provider",
            "mock",
            "--model",
            "mock-vision-v1",
            "--count",
            "4",
            "--mode",
            "both",
            "--seed",
            "42",
            "--max-requests",
            "20",
            "--db",
            str(db_path),
        ],
    )
    assert eval_res.exit_code == 0
    assert "Kind: MOCK" in eval_res.stdout

    exp_list_res = runner.invoke(cli_app, ["experiments", "--db", str(db_path), "--json"])
    assert exp_list_res.exit_code == 0
    exps = json.loads(exp_list_res.stdout)
    assert len(exps) == 1
    exp_id = exps[0]["experiment_id"]

    report_dir = tmp_path / "mock_report"
    rep_res = runner.invoke(
        cli_app,
        ["report", "--experiment", exp_id, "--output", str(report_dir), "--db", str(db_path)],
    )
    assert rep_res.exit_code == 0
    for expected in (
        "experiment_summary.json",
        "task_results.csv",
        "model_comparison.csv",
        "question_family_metrics.csv",
        "question_family_metrics.json",
        "difficulty_metrics.csv",
        "difficulty_metrics.json",
        "counterfactual_metrics.json",
        "ablation_metrics.json",
        "failure_cases.json",
        "research_report.md",
    ):
        assert (report_dir / expected).is_file()
    md_text = (report_dir / "research_report.md").read_text(encoding="utf-8")
    assert "MOCK INFRASTRUCTURE RUN" in md_text


def test_readonly_api_endpoints_and_twin_report(tmp_path: Path) -> None:
    db_path = tmp_path / "api_test.db"
    store = ExperimentStore(db_path)
    sampled = sample_twin_pairs(Path("datasets/phase04_twins"), pair_count=6, seed=42)
    exp = run_evaluation(
        dataset_dir=Path("datasets/phase04_twins"),
        sampled=sampled,
        provider=MockProvider(),
        model="mock-twin-v1",
        mode_selection=ModeSelection.IMAGE,
        budget=BudgetConfig(max_requests=30, backoff_base_seconds=0.0),
        store=store,
    )
    written = generate_experiment_report(
        experiment_id=exp.experiment_id,
        store=store,
        output_dir=tmp_path / "twin_rep",
    )
    assert written["counterfactual_metrics_json"].is_file()

    cfg = load_config(
        env={
            "FLOWTRACE_ENV": "test",
            "FLOWTRACE_DATA_DIR": "datasets",
            "FLOWTRACE_DB_PATH": str(db_path),
            "ANTHROPIC_API_KEY": "sk-secret-must-never-leak-over-http",
        }
    )
    client = TestClient(create_app(config=cfg))

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["phase"] == "phase-07-visual-dashboard"

    r_ds = client.get("/api/datasets")
    assert r_ds.status_code == 200
    ds_ids = {d["dataset_id"] for d in r_ds.json()}
    assert "twins_ffaf547f9d0c" in ds_ids

    r_stats = client.get("/api/datasets/twins_ffaf547f9d0c/stats")
    assert r_stats.status_code == 200
    assert r_stats.json()["validation_report"]["valid_pairs"] == 100

    r_exps = client.get("/api/experiments")
    assert r_exps.status_code == 200
    assert len(r_exps.json()) == 1

    r_det = client.get(f"/api/experiments/{exp.experiment_id}")
    assert r_det.status_code == 200
    assert "sk-secret-must-never-leak-over-http" not in r_det.text

    r_met = client.get(f"/api/experiments/{exp.experiment_id}/metrics")
    assert r_met.status_code == 200
    assert r_met.json()["counterfactual"]["pair_metrics"]["total_pairs"] == 6

    r_fail = client.get(f"/api/experiments/{exp.experiment_id}/failures")
    assert r_fail.status_code == 200

    r_pairs = client.get("/api/pairs?dataset_id=twins_ffaf547f9d0c&limit=5")
    assert r_pairs.status_code == 200
    assert len(r_pairs.json()) == 5

    # Reject path-traversal attempts
    assert client.get("/api/datasets/..%2F..%2Fsecrets/stats").status_code in (404, 422)
    assert client.get("/api/experiments/does_not_exist").status_code == 404
