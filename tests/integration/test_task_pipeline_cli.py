"""Integration tests for Phase 03 task generation, validation, inspection, and stats CLI."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from flowtrace.cli import app as cli_app
from flowtrace.schemas.question import BenchmarkTaskRecord, QuestionFamily, TaskDatasetManifest

runner = CliRunner()


def test_cli_generate_validate_inspect_and_stats_end_to_end(tmp_path: Path) -> None:
    scenes_dir = tmp_path / "scenes_src"
    tasks_dir = tmp_path / "tasks_out"

    # Generate 6 diverse scenes (1 per topology family)
    gen_scenes_res = runner.invoke(
        cli_app,
        [
            "generate-scenes",
            "--count",
            "6",
            "--seed",
            "77",
            "--difficulty",
            "3",
            "--output",
            str(scenes_dir),
        ],
    )
    assert gen_scenes_res.exit_code == 0, gen_scenes_res.stdout + gen_scenes_res.stderr

    # Generate 45 tasks across those 6 scenes
    gen_tasks_res = runner.invoke(
        cli_app,
        [
            "generate-tasks",
            "--scenes",
            str(scenes_dir),
            "--count",
            "45",
            "--seed",
            "42",
            "--output",
            str(tasks_dir),
        ],
    )
    assert gen_tasks_res.exit_code == 0, gen_tasks_res.stdout + gen_tasks_res.stderr

    manifest = TaskDatasetManifest.model_validate_json(
        (tasks_dir / "manifest.json").read_text(encoding="utf-8")
    )
    assert (tasks_dir / "tasks.jsonl").is_file()
    assert (tasks_dir / "model_tasks.jsonl").is_file()
    assert (tasks_dir / "validation_report.json").is_file()
    assert (tasks_dir / "generation_report.json").is_file()
    assert (tasks_dir / "rejected_tasks.jsonl").is_file()

    # Images are stored once per unique scene, not duplicated per task
    png_files = list((tasks_dir / "images").glob("*.png"))
    assert len(png_files) <= 6

    # Model-facing export must never contain reference answers or internal metadata
    model_lines = [
        json.loads(ln)
        for ln in (tasks_dir / "model_tasks.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    assert len(model_lines) == 45
    for obj in model_lines:
        assert "reference_answer" not in obj
        assert "scene_id" not in obj
        assert "question_spec" not in obj

    # Validate-tasks must succeed cleanly
    val_res = runner.invoke(cli_app, ["validate-tasks", "--dataset", str(tasks_dir)])
    assert val_res.exit_code == 0, val_res.stdout + val_res.stderr
    assert "PASSED" in val_res.stdout

    # Inspect first task and dataset-stats
    first_task_id = model_lines[0]["task_id"]
    insp_res = runner.invoke(
        cli_app, ["inspect-task", "--dataset", str(tasks_dir), "--task-id", first_task_id]
    )
    assert insp_res.exit_code == 0
    insp_json = json.loads(insp_res.stdout)
    assert insp_json["internal_record"]["task_id"] == first_task_id
    assert "reference_answer" not in insp_json["model_facing_view"]

    stats_res = runner.invoke(cli_app, ["dataset-stats", "--dataset", str(tasks_dir)])
    assert stats_res.exit_code == 0
    stats_json = json.loads(stats_res.stdout)
    assert stats_json["dataset_id"] == manifest.dataset_id
    assert stats_json["generation_report"]["accepted_count"] == 45

    # Reproducibility check: same seed yields identical task IDs
    tasks_dir_2 = tmp_path / "tasks_out_2"
    gen_tasks_res_2 = runner.invoke(
        cli_app,
        [
            "generate-tasks",
            "--scenes",
            str(scenes_dir),
            "--count",
            "45",
            "--seed",
            "42",
            "--output",
            str(tasks_dir_2),
        ],
    )
    assert gen_tasks_res_2.exit_code == 0
    assert (tasks_dir / "tasks.jsonl").read_text(encoding="utf-8") == (
        tasks_dir_2 / "tasks.jsonl"
    ).read_text(encoding="utf-8")

    # Negative mutation test: corrupt reference answer in tasks.jsonl -> validate-tasks MUST fail!
    task_lines = (tasks_dir / "tasks.jsonl").read_text(encoding="utf-8").splitlines()
    first_rec = BenchmarkTaskRecord.model_validate_json(task_lines[0])
    bad_ans = not first_rec.reference_answer if isinstance(first_rec.reference_answer, bool) else (
        999999 if isinstance(first_rec.reference_answer, int) else ["INVALID_CORRUPT_ID"]
    )
    if first_rec.question_family == QuestionFamily.STATE_RECOGNITION:
        bad_ans = "corrupted_state"
    corrupted = first_rec.model_copy(update={"reference_answer": bad_ans})
    task_lines[0] = corrupted.model_dump_json()
    (tasks_dir / "tasks.jsonl").write_text("\n".join(task_lines) + "\n", encoding="utf-8")

    bad_val_res = runner.invoke(cli_app, ["validate-tasks", "--dataset", str(tasks_dir)])
    assert bad_val_res.exit_code != 0
    assert "FAILED" in bad_val_res.stdout
