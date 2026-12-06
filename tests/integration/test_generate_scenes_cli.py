"""Integration tests for `flowtrace generate-scenes` CLI and manifest integrity."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image
from typer.testing import CliRunner

from flowtrace.cli import app as cli_app
from flowtrace.schemas.generation import DatasetManifest, SceneValidationResult
from flowtrace.schemas.scene import SceneGraph

runner = CliRunner()


def test_cli_generate_scenes_help() -> None:
    res = runner.invoke(cli_app, ["generate-scenes", "--help"])
    assert res.exit_code == 0
    assert "--count" in res.stdout
    assert "--topology" in res.stdout
    assert "--theme" in res.stdout
    assert "--difficulty" in res.stdout


def test_cli_generate_scenes_bypass_monochrome_and_manifest_integrity(tmp_path: Path) -> None:
    out_dir = tmp_path / "bypass_mono"
    res = runner.invoke(
        cli_app,
        [
            "generate-scenes",
            "--count",
            "4",
            "--seed",
            "42",
            "--topology",
            "bypass",
            "--difficulty",
            "2",
            "--theme",
            "monochrome",
            "--output",
            str(out_dir),
            "--contact-sheet",
        ],
    )
    assert res.exit_code == 0, res.stdout + res.stderr

    manifest_path = out_dir / "manifest.json"
    assert manifest_path.is_file()
    manifest = DatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))

    assert manifest.master_seed == 42
    assert manifest.summary_metrics.accepted_count == 4
    assert manifest.summary_metrics.topology_distribution == {"bypass": 4}
    assert manifest.summary_metrics.theme_distribution == {"monochrome": 4}
    assert (out_dir / "contact_sheet.png").is_file()

    for entry in manifest.scenes:
        scene_path = out_dir / entry.relative_paths["scene_json"]
        svg_path = out_dir / entry.relative_paths["diagram_svg"]
        png_path = out_dir / entry.relative_paths["diagram_png"]
        val_path = out_dir / entry.relative_paths["validation_json"]

        assert not Path(entry.relative_paths["scene_json"]).is_absolute()
        scene = SceneGraph.from_json(scene_path.read_text(encoding="utf-8"))
        assert scene.scene_id == entry.scene_id

        val = SceneValidationResult.model_validate_json(val_path.read_text(encoding="utf-8"))
        assert val.passed is True

        # Verify checksums match written files
        assert (
            hashlib.sha256(scene_path.read_bytes()).hexdigest()
            == entry.checksums["scene_json_sha256"]
        )
        assert (
            hashlib.sha256(svg_path.read_bytes()).hexdigest()
            == entry.checksums["diagram_svg_sha256"]
        )
        assert (
            hashlib.sha256(png_path.read_bytes()).hexdigest()
            == entry.checksums["diagram_png_sha256"]
        )

        with Image.open(png_path) as im:
            assert im.format == "PNG"
            assert im.size == (val.png_width, val.png_height)

    # Re-running without --overwrite must fail with nonzero exit code
    refuse_res = runner.invoke(
        cli_app,
        ["generate-scenes", "--count", "2", "--output", str(out_dir)],
    )
    assert refuse_res.exit_code != 0


def test_cli_generate_scenes_invalid_options_return_nonzero(tmp_path: Path) -> None:
    bad_topo = runner.invoke(
        cli_app,
        [
            "generate-scenes",
            "--count",
            "1",
            "--topology",
            "nonexistent",
            "--output",
            str(tmp_path / "x"),
        ],
    )
    assert bad_topo.exit_code != 0

    bad_theme = runner.invoke(
        cli_app,
        ["generate-scenes", "--count", "1", "--theme", "neon", "--output", str(tmp_path / "y")],
    )
    assert bad_theme.exit_code != 0

    bad_diff = runner.invoke(
        cli_app,
        ["generate-scenes", "--count", "1", "--difficulty", "99", "--output", str(tmp_path / "z")],
    )
    assert bad_diff.exit_code != 0
