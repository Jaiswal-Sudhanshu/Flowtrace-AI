"""Integration tests for Phase 04/05 twin generation, validation, and mutation lab CLI."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from flowtrace.cli import app as cli_app
from flowtrace.schemas.counterfactual import (
    CounterfactualPairRecord,
    TwinDatasetManifest,
)
from flowtrace.schemas.mutation import MutationReport

runner = CliRunner()


def test_cli_twins_and_mutation_lab_end_to_end(tmp_path: Path) -> None:
    scenes_dir = tmp_path / "scenes"
    tasks_dir = tmp_path / "tasks"
    twins_dir = tmp_path / "twins"
    mut_report_path = tmp_path / "mutation_report.json"

    res_s = runner.invoke(
        cli_app,
        [
            "generate-scenes",
            "--count",
            "6",
            "--seed",
            "77",
            "--difficulty",
            "2",
            "--output",
            str(scenes_dir),
        ],
    )
    assert res_s.exit_code == 0, res_s.stdout + res_s.stderr

    res_t = runner.invoke(
        cli_app,
        [
            "generate-tasks",
            "--scenes",
            str(scenes_dir),
            "--count",
            "40",
            "--seed",
            "42",
            "--output",
            str(tasks_dir),
        ],
    )
    assert res_t.exit_code == 0, res_t.stdout + res_t.stderr

    res_tw = runner.invoke(
        cli_app,
        [
            "generate-twins",
            "--dataset",
            str(tasks_dir),
            "--count",
            "20",
            "--seed",
            "42",
            "--output",
            str(twins_dir),
        ],
    )
    assert res_tw.exit_code == 0, res_tw.stdout + res_tw.stderr

    manifest = TwinDatasetManifest.model_validate_json(
        (twins_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert (twins_dir / "pairs.jsonl").is_file()
    assert (twins_dir / "tasks.jsonl").is_file()
    assert (twins_dir / "model_tasks.jsonl").is_file()
    assert (twins_dir / "audit" / "gallery.html").is_file()
    assert (twins_dir / "audit" / "audit_report.md").is_file()

    # Model-facing export must have opaque image filenames and zero pair/answer leakage
    model_rows = [
        json.loads(ln)
        for ln in (twins_dir / "model_tasks.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    assert len(model_rows) >= 20
    for row in model_rows:
        assert "reference_answer" not in row
        assert "pair_id" not in row
        assert "pair_category" not in row
        assert row["image_path"].startswith("images/img_")

    # validate-twins succeeds
    res_val = runner.invoke(cli_app, ["validate-twins", "--dataset", str(twins_dir)])
    assert res_val.exit_code == 0, res_val.stdout + res_val.stderr
    assert "PASSED" in res_val.stdout

    # twin-stats & inspect-pair succeed
    res_stats = runner.invoke(cli_app, ["twin-stats", "--dataset", str(twins_dir)])
    assert res_stats.exit_code == 0
    stats_json = json.loads(res_stats.stdout)
    assert stats_json["dataset_id"] == manifest.dataset_id

    first_pair = CounterfactualPairRecord.model_validate_json(
        (twins_dir / "pairs.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )
    res_insp = runner.invoke(
        cli_app, ["inspect-pair", "--dataset", str(twins_dir), "--pair-id", first_pair.pair_id]
    )
    assert res_insp.exit_code == 0
    assert json.loads(res_insp.stdout)["pair_id"] == first_pair.pair_id

    # mutation-test succeeds and achieves high kill rate with zero false rejections on controls
    res_mut = runner.invoke(
        cli_app,
        ["mutation-test", "--dataset", str(twins_dir), "--output", str(mut_report_path)],
    )
    assert res_mut.exit_code == 0, res_mut.stdout + res_mut.stderr
    mut_report = MutationReport.model_validate_json(mut_report_path.read_text(encoding="utf-8"))
    assert mut_report.applicable_mutations >= 50
    assert mut_report.control_count >= 5
    assert mut_report.control_false_rejections == 0
    assert mut_report.mutation_score >= 0.95

    # Corrupting a twin image in pairs.jsonl must make validate-twins fail with nonzero exit
    pair_lines = (twins_dir / "pairs.jsonl").read_text(encoding="utf-8").splitlines()
    corrupted = first_pair.model_copy(update={"twin_image_path": first_pair.original_image_path})
    pair_lines[0] = corrupted.model_dump_json()
    (twins_dir / "pairs.jsonl").write_text("\n".join(pair_lines) + "\n", encoding="utf-8")

    bad_val = runner.invoke(cli_app, ["validate-twins", "--dataset", str(twins_dir)])
    assert bad_val.exit_code != 0
    assert "FAILED" in bad_val.stdout
