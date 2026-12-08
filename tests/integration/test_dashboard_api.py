"""Integration tests for Phase 07 read-only dashboard endpoints and security boundaries."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from flowtrace.api.app import create_app
from flowtrace.config import load_config
from flowtrace.evaluation.providers import MockProvider
from flowtrace.evaluation.runner import run_evaluation
from flowtrace.evaluation.sampler import sample_twin_pairs
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.schemas.evaluation import BudgetConfig, ModeSelection


def _test_client(tmp_path: Path, *, with_mock_twin_run: bool = False) -> tuple[TestClient, str]:
    db_path = tmp_path / "dash.db"
    exp_id = ""
    if with_mock_twin_run:
        store = ExperimentStore(db_path)
        sampled = sample_twin_pairs(Path("datasets/phase04_twins"), pair_count=6, seed=42)
        exp = run_evaluation(
            dataset_dir=Path("datasets/phase04_twins"),
            sampled=sampled,
            provider=MockProvider(),
            model="mock-dash-v1",
            mode_selection=ModeSelection.IMAGE,
            budget=BudgetConfig(max_requests=20, backoff_base_seconds=0.0),
            store=store,
        )
        exp_id = exp.experiment_id

    cfg = load_config(
        env={
            "FLOWTRACE_ENV": "test",
            "FLOWTRACE_DATA_DIR": "datasets",
            "FLOWTRACE_REPORTS_DIR": "reports",
            "FLOWTRACE_DB_PATH": str(db_path),
            "ANTHROPIC_API_KEY": "sk-secret-value-never-exposed",
        }
    )
    return TestClient(create_app(config=cfg)), exp_id


def test_overview_empty_state_and_task_explorer(tmp_path: Path) -> None:
    client, _ = _test_client(tmp_path, with_mock_twin_run=False)

    # Empty experiment DB should report pending live evaluation honestly (never fabricated)
    ov = client.get("/api/overview")
    assert ov.status_code == 200
    ov_json = ov.json()
    assert ov_json["accepted_benchmark_tasks"] == 300
    assert ov_json["unique_scenes"] == 30
    assert ov_json["accepted_twin_pairs"] == 100
    assert ov_json["solver_agreement_rate"] == 1.0
    assert ov_json["mutation_score"] == 1.0
    assert ov_json["live_evaluation_status"] == "pending"
    acc = ov_json["benchmark_accounting"]
    assert acc["enumerated_candidates"] == 1558
    assert acc["ineligible_candidates"] == 826
    assert acc["duplicate_candidates"] == 0
    assert acc["attempted_validation"] == 1558
    assert acc["validation_failures"] == 0
    assert acc["eligible_unselected_candidates"] == 1258
    assert acc["accepted_tasks"] == 300
    assert acc["pre_selection_solver_agreed"] == 1558
    assert acc["pre_selection_solver_total"] == 1558
    assert acc["exported_solver_agreed"] == 300
    assert acc["exported_solver_total"] == 300
    assert "sk-secret-value-never-exposed" not in ov.text

    # Paginated task explorer + filters + detail
    tasks = client.get(
        "/api/datasets/bmk_29aaaa2aa774/tasks?question_family=critical_component&limit=5"
    )
    assert tasks.status_code == 200
    t_body = tasks.json()
    assert t_body["total"] == 23
    assert len(t_body["items"]) == 5
    first_id = t_body["items"][0]["task_id"]

    det = client.get(f"/api/datasets/bmk_29aaaa2aa774/tasks/{first_id}")
    assert det.status_code == 200
    d_body = det.json()
    assert d_body["task_id"] == first_id
    assert "reference_answer" in d_body
    assert d_body["primary_solver_result"]["success"] is True

    # Safe diagram image serving & traversal rejection
    img_res = client.get(d_body["image_url"])
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/png"
    assert img_res.content.startswith(b"\x89PNG")

    assert (
        client.get("/api/datasets/bmk_29aaaa2aa774/files/tasks.jsonl").status_code in (400, 403)
    )
    assert (
        client.get("/api/datasets/bmk_29aaaa2aa774/files/scenes/scene_000001/scene.json").status_code
        == 403
    )
    assert (
        client.get("/api/datasets/bmk_29aaaa2aa774/files/images/../tasks.jsonl").status_code
        in (400, 403, 404)
    )


def test_twin_lab_mutation_downloads_and_playground(tmp_path: Path) -> None:
    client, exp_id = _test_client(tmp_path, with_mock_twin_run=True)

    # Filtered twin search + model overlay
    tw = client.get(
        f"/api/twins/search?pair_category=answer_changing_semantic&experiment_id={exp_id}&limit=10"
    )
    assert tw.status_code == 200
    tw_body = tw.json()
    assert tw_body["total"] == 50
    assert len(tw_body["items"]) == 10
    assert tw_body["items"][0]["mask_image_url"] is not None

    # Random twin endpoint
    rand = client.get("/api/twins/random?pair_category=appearance_only")
    assert rand.status_code == 200
    assert rand.json()["pair_category"] == "appearance_only"

    # Mutation Validation Lab
    mut = client.get("/api/validation/mutation?category=twin_integrity")
    assert mut.status_code == 200
    assert mut.json()["report"]["mutation_score"] == 1.0
    assert len(mut.json()["report"]["cases"]) == 12

    # Whitelisted report downloads
    dl_json = client.get(f"/api/reports/{exp_id}/download/experiment_summary.json")
    assert dl_json.status_code == 200
    dl_csv = client.get(f"/api/reports/{exp_id}/download/task_results.csv")
    assert dl_csv.status_code == 200
    assert "text/csv" in dl_csv.headers["content-type"]
    assert client.get(f"/api/reports/{exp_id}/download/secret.txt").status_code == 404

    # Deterministic Scene Playground (zero LLMs, dual-solver SVG output)
    pg_scenes = client.get("/api/playground/scenes")
    assert pg_scenes.status_code == 200
    scenes = pg_scenes.json()
    assert len(scenes) >= 1
    sc = scenes[0]
    sim = client.post(
        "/api/playground/simulate",
        json={
            "dataset_id": sc["dataset_id"],
            "scene_id": sc["scene_id"],
            "target_component_id": sc["components"][0]["component_id"],
            "task_id": sc["questions"][0]["task_id"],
        },
    )
    assert sim.status_code == 200
    sim_body = sim.json()
    assert "<svg" in sim_body["before_svg"]
    assert "<svg" in sim_body["after_svg"]
    assert sim_body["solvers_agreed_before"] is True
    assert sim_body["solvers_agreed_after"] is True


def test_missing_mutation_artifact_returns_404_instead_of_fake_data(tmp_path: Path) -> None:
    empty_reports = tmp_path / "empty_reports"
    empty_reports.mkdir()
    cfg = load_config(
        env={
            "FLOWTRACE_ENV": "test",
            "FLOWTRACE_DATA_DIR": "datasets",
            "FLOWTRACE_REPORTS_DIR": str(empty_reports),
            "FLOWTRACE_DB_PATH": str(tmp_path / "empty.db"),
        }
    )
    client = TestClient(create_app(config=cfg))
    assert client.get("/api/validation/mutation").status_code == 404
    assert client.get("/api/validation/mutation/download").status_code == 404


def test_production_static_frontend_and_no_credentials_startup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body><div id='root'>FlowTrace</div></body></html>")
    (assets_dir / "app.js").write_text("console.log('ok');")
    monkeypatch.setenv("FLOWTRACE_FRONTEND_DIST", str(dist_dir))

    monkeypatch.setattr(
        "flowtrace.api.dashboard_service.get_provider_credential_status",
        lambda: {"google_gemini": False, "openai": False, "anthropic": False},
    )
    monkeypatch.setenv("FLOWTRACE_AUTO_RESTORE_SUBMISSION", "0")
    cfg = load_config(
        env={
            "FLOWTRACE_ENV": "production",
            "FLOWTRACE_DATA_DIR": "datasets",
            "FLOWTRACE_REPORTS_DIR": "reports",
            "FLOWTRACE_DB_PATH": str(tmp_path / "empty.db"),
        }
    )
    client = TestClient(create_app(config=cfg))

    root_res = client.get("/")
    assert root_res.status_code == 200
    assert "FlowTrace" in root_res.text
    for route in ("/explorer", "/twins", "/evaluation", "/validation", "/methodology"):
        spa_res = client.get(route)
        assert spa_res.status_code == 200
        assert "FlowTrace" in spa_res.text
    asset_res = client.get("/assets/app.js")
    assert asset_res.status_code == 200
    assert "console.log" in asset_res.text
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/does-not-exist").status_code == 404
    ov = client.get("/api/overview").json()
    assert ov["provider_credentials_configured"] == {
        "google_gemini": False,
        "openai": False,
        "anthropic": False,
    }
    assert ov["live_evaluation_status"] == "pending"


def test_production_fresh_db_restores_sanitized_gemini_stage_a(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FLOWTRACE_AUTO_RESTORE_SUBMISSION", "1")
    monkeypatch.setattr(
        "flowtrace.api.dashboard_service.get_provider_credential_status",
        lambda: {"google_gemini": False, "openai": False, "anthropic": False},
    )
    fresh_db = tmp_path / "fresh_subdir" / "flowtrace.db"
    assert not fresh_db.exists()

    cfg = load_config(
        env={
            "FLOWTRACE_ENV": "production",
            "FLOWTRACE_DATA_DIR": "datasets",
            "FLOWTRACE_REPORTS_DIR": "reports",
            "FLOWTRACE_DB_PATH": str(fresh_db),
        }
    )
    client = TestClient(create_app(config=cfg))
    assert fresh_db.is_file()

    ov = client.get("/api/overview").json()
    assert ov["live_evaluation_status"] == "available"
    assert ov["successful_live_experiments_count"] == 1
    assert ov["live_experiments_count"] == 1

    metrics = client.get("/api/experiments/exp_708d813ce451/metrics").json()
    img_summary = metrics["mode_summaries"]["image"]
    assert img_summary["valid_accuracy"]["numerator"] == 4
    assert img_summary["valid_accuracy"]["denominator"] == 5
    assert img_summary["valid_accuracy"]["value"] == 0.8
    assert img_summary["total_input_tokens"] == 6598
    assert img_summary["total_output_tokens"] == 61
    assert img_summary["mean_latency_ms"] == 2908.3
    assert metrics["failure_counts"] == {"multi_hop_path_error": 1}
    assert metrics["representative_failures"][0]["task_id"] == "ft_2028a84ddcad62"
    assert metrics["representative_failures"][0]["parsed_answer"] == 7

    dl_md = client.get("/api/reports/exp_708d813ce451/download/research_report.md")
    assert dl_md.status_code == 200
    assert "exp_708d813ce451" in dl_md.text
