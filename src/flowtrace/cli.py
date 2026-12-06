"""Typer CLI entrypoint for FlowTrace AI."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import typer

from flowtrace import __version__
from flowtrace.config import (
    DEFAULT_CONFIG_PATH,
    PROVIDER_ENV_VARS,
    ConfigError,
    get_provider_credential_status,
    load_config,
)
from flowtrace.counterfactual.generator import TwinGenerationError, generate_twin_dataset
from flowtrace.evaluation.providers import (
    MockProvider,
    ProviderError,
    create_provider,
    list_provider_statuses,
)
from flowtrace.evaluation.reports import generate_experiment_report
from flowtrace.evaluation.runner import resume_experiment, run_evaluation
from flowtrace.evaluation.sampler import sample_benchmark_tasks, sample_twin_pairs
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.generator.pipeline import GenerationError, generate_scene_dataset
from flowtrace.schemas.counterfactual import (
    CounterfactualPairRecord,
    InterventionOperator,
    PairCategory,
    TwinDatasetManifest,
    TwinGenerationReport,
    TwinValidationReport,
)
from flowtrace.schemas.evaluation import (
    BudgetConfig,
    DryRunPlan,
    ModeSelection,
    ProviderName,
    SamplingStrategy,
)
from flowtrace.schemas.generation import TopologyFamily, VisualTheme
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    QuestionFamily,
    TaskDatasetManifest,
    TaskGenerationReport,
    TaskValidationReport,
)
from flowtrace.schemas.task import AnswerType
from flowtrace.tasks.factory import TaskGenerationError, generate_benchmark_tasks
from flowtrace.validation.mutation_lab import run_mutation_laboratory
from flowtrace.validation.task_validator import validate_task_dataset
from flowtrace.validation.twin_validator import validate_twin_dataset

app = typer.Typer(
    name="flowtrace",
    no_args_is_help=True,
    help=(
        "FlowTrace AI CLI (Phase 08: Benchmark, Validation, Evaluation & Reproduction).\n\n"
        "Supports deterministic synthetic datasets, dual-solver validation, twins,\n"
        "mutation testing, budget-aware model evaluation, reports, and reproduction."
    ),
)


def _probe_binary(command: list[str]) -> tuple[bool, str]:
    """Run a quick version/status probe for an external executable."""
    executable = shutil.which(command[0])
    if executable is None:
        return False, "not found on PATH"
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"error: {exc}"

    output = (completed.stdout or completed.stderr).strip().splitlines()
    summary = output[0] if output else f"exit code {completed.returncode}"
    return completed.returncode == 0, summary


def _check_python_dependency(import_name: str, dist_name: str) -> dict[str, Any]:
    """Check whether a Python package can be found and resolve its installed version."""
    spec = importlib.util.find_spec(import_name)
    if spec is None:
        return {"installed": False, "version": None}
    try:
        ver = importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        ver = "installed (version unknown)"
    return {"installed": True, "version": ver}


def collect_doctor_report(config_path: Path | None = None) -> dict[str, Any]:
    """Collect actual environment, dependency, tool, and credential status."""
    core_packages = {
        "pydantic": _check_python_dependency("pydantic", "pydantic"),
        "pydantic_settings": _check_python_dependency("pydantic_settings", "pydantic-settings"),
        "pyyaml": _check_python_dependency("yaml", "PyYAML"),
        "typer": _check_python_dependency("typer", "typer"),
        "fastapi": _check_python_dependency("fastapi", "fastapi"),
        "uvicorn": _check_python_dependency("uvicorn", "uvicorn"),
        "networkx": _check_python_dependency("networkx", "networkx"),
        "numpy": _check_python_dependency("numpy", "numpy"),
        "pillow": _check_python_dependency("PIL", "pillow"),
        "resvg_py": _check_python_dependency("resvg_py", "resvg-py"),
        "httpx": _check_python_dependency("httpx", "httpx"),
    }
    dev_packages = {
        "pytest": _check_python_dependency("pytest", "pytest"),
        "ruff": _check_python_dependency("ruff", "ruff"),
    }

    git_ok, git_detail = _probe_binary(["git", "--version"])
    node_ok, node_detail = _probe_binary(["node", "--version"])
    docker_cli_ok, docker_cli_detail = _probe_binary(["docker", "--version"])
    docker_daemon_ok, docker_daemon_detail = (
        _probe_binary(["docker", "info", "--format", "{{.ServerVersion}}"])
        if docker_cli_ok
        else (False, "docker CLI not available")
    )

    target_config = config_path or DEFAULT_CONFIG_PATH
    try:
        load_config(target_config)
        config_status = {"valid": True, "path": str(target_config), "error": None}
    except ConfigError as exc:
        config_status = {"valid": False, "path": str(target_config), "error": str(exc)}

    provider_status = get_provider_credential_status()

    return {
        "flowtrace_version": __version__,
        "phase": "phase-08-production-audit",
        "python": {
            "version": platform.python_version(),
            "executable": sys.executable,
            "in_virtualenv": sys.prefix != sys.base_prefix,
            "platform": platform.platform(),
        },
        "core_dependencies": core_packages,
        "optional_dev_dependencies": dev_packages,
        "external_tools": {
            "git": {"available": git_ok, "detail": git_detail},
            "node": {
                "available": node_ok,
                "detail": node_detail,
                "note": "used to build frontend dashboard",
            },
            "docker_cli": {"available": docker_cli_ok, "detail": docker_cli_detail},
            "docker_daemon": {"available": docker_daemon_ok, "detail": docker_daemon_detail},
        },
        "api_credentials_configured": {
            PROVIDER_ENV_VARS[provider]: configured
            for provider, configured in provider_status.items()
        },
        "config": config_status,
        "unimplemented_modules": [],
    }


@app.command()
def version() -> None:
    """Print the installed FlowTrace AI version."""
    typer.echo(
        f"FlowTrace AI v{__version__} (Phase 08: Production Benchmark & Visual Evaluation)"
    )


@app.command()
def doctor(
    config_path: Path | None = typer.Option(
        None,
        "--config",
        "-c",
        help="Optional configuration file to validate.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit diagnostics report as JSON.",
    ),
) -> None:
    """Inspect environment availability, dependencies, and configuration health."""
    report = collect_doctor_report(config_path=config_path)
    if json_output:
        typer.echo(json.dumps(report, indent=2))
        return

    typer.echo(f"FlowTrace AI v{report['flowtrace_version']} ({report['phase']})")
    py = report["python"]
    typer.echo(
        f"Python: {py['version']} | venv={py['in_virtualenv']} | {py['executable']}"
    )

    typer.echo("\nCore dependencies:")
    for name, info in report["core_dependencies"].items():
        status = info["version"] if info["installed"] else "MISSING"
        typer.echo(f"  - {name}: {status}")

    typer.echo("\nOptional/dev dependencies:")
    for name, info in report["optional_dev_dependencies"].items():
        status = info["version"] if info["installed"] else "missing (optional)"
        typer.echo(f"  - {name}: {status}")

    typer.echo("\nExternal tools:")
    for name, info in report["external_tools"].items():
        state = "available" if info["available"] else "unavailable"
        typer.echo(f"  - {name}: {state} ({info['detail']})")

    typer.echo("\nOptional API credentials (values never printed):")
    for env_var, is_set in report["api_credentials_configured"].items():
        state = "configured" if is_set else "not set (optional for offline benchmark & UI)"
        typer.echo(f"  - {env_var}: {state}")

    cfg = report["config"]
    cfg_state = "valid" if cfg["valid"] else f"INVALID ({cfg['error']})"
    typer.echo(f"\nConfiguration ({cfg['path']}): {cfg_state}")

    if report["unimplemented_modules"]:
        typer.echo("\nPlanned modules: " + ", ".join(report["unimplemented_modules"]))


@app.command()
def config(
    config_path: Path | None = typer.Option(
        None,
        "--config",
        "-c",
        help="Path to YAML configuration file (defaults to configs/default.yaml).",
    ),
) -> None:
    """Load, validate, and print configuration without revealing secrets."""
    try:
        cfg = load_config(config_path)
    except ConfigError as exc:
        typer.echo(f"Configuration error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(json.dumps(cfg.to_safe_dict(), indent=2))


@app.command("generate-scenes")
def generate_scenes(
    count: int = typer.Option(10, "--count", "-n", min=1, help="Number of scenes to generate."),
    seed: int = typer.Option(42, "--seed", "-s", min=0, help="Master random seed."),
    difficulty: str = typer.Option(
        "mixed",
        "--difficulty",
        "-d",
        help="Difficulty level ('1'..'5' or 'mixed').",
    ),
    topology: str = typer.Option(
        "all",
        "--topology",
        help=(
            "Topology family ('all' or linear|parallel_branching|bypass|"
            "converging|multi_stage|recirculation)."
        ),
    ),
    theme: str = typer.Option(
        "engineering",
        "--theme",
        help="Visual theme (engineering|monochrome|blueprint|mixed).",
    ),
    output: Path = typer.Option(
        Path("datasets/scenes"),
        "--output",
        "-o",
        help="Output dataset directory.",
    ),
    width: int | None = typer.Option(
        None,
        "--width",
        min=320,
        help="Optional target PNG width in pixels (preserves aspect ratio).",
    ),
    overwrite: bool = typer.Option(
        False,
        "--overwrite",
        help="Allow overwriting an existing non-empty output directory.",
    ),
    contact_sheet: bool = typer.Option(
        False,
        "--contact-sheet",
        help="Generate a labeled contact_sheet.png from representative diagrams.",
    ),
) -> None:
    """Generate a validated dataset of synthetic industrial process diagrams."""
    valid_topos = {"all", *(t.value for t in TopologyFamily)}
    if topology.strip().lower() not in valid_topos:
        typer.echo(
            f"Invalid topology {topology!r}. Choose from: {', '.join(sorted(valid_topos))}.",
            err=True,
        )
        raise typer.Exit(code=1)

    valid_themes = {"mixed", *(t.value for t in VisualTheme)}
    if theme.strip().lower() not in valid_themes:
        typer.echo(
            f"Invalid theme {theme!r}. Choose from: {', '.join(sorted(valid_themes))}.",
            err=True,
        )
        raise typer.Exit(code=1)

    try:
        manifest = generate_scene_dataset(
            output_dir=output,
            count=count,
            master_seed=seed,
            difficulty=difficulty,
            topology=topology,
            theme=theme,
            png_width=width,
            overwrite=overwrite,
            contact_sheet=contact_sheet,
        )
    except (GenerationError, ValueError) as exc:
        typer.echo(f"Scene generation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    m = manifest.summary_metrics
    typer.echo(f"Dataset ID: {manifest.dataset_id}")
    typer.echo(f"Output directory: {output}")
    typer.echo(
        f"Accepted: {m.accepted_count}/{m.requested_count} | "
        f"Rejected attempts: {m.rejected_attempts} | "
        f"Duration: {m.duration_seconds:.2f}s"
    )
    typer.echo(
        f"Average components: {m.avg_components} | Average edges: {m.avg_edges}"
    )
    typer.echo(f"Topology distribution: {m.topology_distribution}")
    typer.echo(f"Difficulty distribution: {m.difficulty_distribution}")
    typer.echo(f"Theme distribution: {m.theme_distribution}")
    if m.rejection_reasons:
        typer.echo(f"Rejection reasons: {m.rejection_reasons}")


@app.command("generate-tasks")
def generate_tasks(
    scenes: Path = typer.Option(
        Path("datasets/phase02_demo"),
        "--scenes",
        help="Path to validated Phase 02 scene dataset directory.",
    ),
    count: int = typer.Option(200, "--count", "-n", min=1, help="Target accepted task count."),
    seed: int = typer.Option(42, "--seed", "-s", min=0, help="Master random seed."),
    output: Path = typer.Option(
        Path("datasets/phase03_benchmark"),
        "--output",
        "-o",
        help="Output benchmark task dataset directory.",
    ),
    family: list[str] | None = typer.Option(
        None,
        "--family",
        "-f",
        help="Optional question family filter (repeatable).",
    ),
    difficulty: int | None = typer.Option(
        None,
        "--difficulty",
        "-d",
        min=1,
        max=5,
        help="Optional scene difficulty filter (1..5).",
    ),
    overwrite: bool = typer.Option(
        False,
        "--overwrite",
        help="Allow overwriting an existing non-empty output directory.",
    ),
) -> None:
    """Generate, dual-solve, and export validated visual reasoning benchmark tasks."""
    parsed_families: list[QuestionFamily] | None = None
    if family:
        parsed_families = []
        for item in family:
            try:
                parsed_families.append(QuestionFamily(item.strip().lower()))
            except ValueError as exc:
                valid = ", ".join(q.value for q in QuestionFamily)
                typer.echo(f"Invalid family {item!r}. Choose from: {valid}.", err=True)
                raise typer.Exit(code=1) from exc

    try:
        manifest, gen_report, val_report = generate_benchmark_tasks(
            scenes_dir=scenes,
            output_dir=output,
            count=count,
            master_seed=seed,
            families=parsed_families,
            difficulty=difficulty,
            overwrite=overwrite,
        )
    except (TaskGenerationError, ValueError, FileNotFoundError) as exc:
        typer.echo(f"Task generation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Benchmark Dataset ID: {manifest.dataset_id}")
    typer.echo(f"Output directory: {output}")
    typer.echo(
        f"Accepted: {gen_report.accepted_count}/{gen_report.requested_count} | "
        f"Candidates: {gen_report.total_candidates} | Rejected: {gen_report.rejected_count} | "
        f"Unique scenes: {gen_report.unique_scenes}"
    )
    typer.echo(
        f"Pre-rejection solver agreement: {gen_report.solver_agreement_rate_pre_rejection:.4f} | "
        f"Disagreements: {gen_report.solver_disagreement_count} | "
        f"Semantic duplicates: {gen_report.semantic_duplicate_count}"
    )
    typer.echo(
        f"Duration: gen={gen_report.generation_duration_seconds:.2f}s, "
        f"val={val_report.validation_duration_seconds:.2f}s"
    )
    typer.echo(f"Question family distribution: {gen_report.question_family_distribution}")
    typer.echo(f"Difficulty distribution: {gen_report.difficulty_distribution}")


@app.command("validate-tasks")
def validate_tasks(
    dataset: Path = typer.Option(
        ...,
        "--dataset",
        help="Path to Phase 03 benchmark task dataset directory.",
    ),
) -> None:
    """Recompute dual-solver answers and independently validate a benchmark dataset."""
    try:
        report = validate_task_dataset(dataset)
    except (FileNotFoundError, ValueError) as exc:
        typer.echo(f"Validation error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Dataset ID: {report.dataset_id}")
    typer.echo(
        f"Status: {'PASSED' if report.passed else 'FAILED'} | "
        f"Valid: {report.valid_tasks}/{report.total_tasks} | "
        f"Invalid: {report.invalid_tasks} | "
        f"Disagreements: {report.solver_disagreement_count} | "
        f"Duration: {report.validation_duration_seconds:.2f}s"
    )
    if report.failure_reasons:
        typer.echo(f"Failure reasons: {report.failure_reasons}", err=True)
    if not report.passed:
        raise typer.Exit(code=1)


@app.command("inspect-task")
def inspect_task(
    dataset: Path = typer.Option(
        ...,
        "--dataset",
        help="Path to Phase 03 benchmark task dataset directory.",
    ),
    task_id: str = typer.Option(
        ...,
        "--task-id",
        help="Opaque task identifier to inspect.",
    ),
) -> None:
    """Display full internal details and model-facing view for a single task."""
    tasks_path = dataset / "tasks.jsonl"
    if not tasks_path.is_file():
        typer.echo(f"Tasks file not found: {tasks_path}", err=True)
        raise typer.Exit(code=1)

    found: BenchmarkTaskRecord | None = None
    for line in tasks_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = BenchmarkTaskRecord.model_validate_json(line)
        if rec.task_id == task_id:
            found = rec
            break

    if found is None:
        typer.echo(f"Task {task_id!r} not found in {tasks_path}.", err=True)
        raise typer.Exit(code=1)

    payload = {
        "internal_record": found.model_dump(mode="json"),
        "model_facing_view": found.to_model_facing().model_dump(mode="json"),
    }
    typer.echo(json.dumps(payload, indent=2))


@app.command("dataset-stats")
def dataset_stats(
    dataset: Path = typer.Option(
        ...,
        "--dataset",
        help="Path to Phase 03 benchmark task dataset directory.",
    ),
) -> None:
    """Display distribution and validation summary statistics for a task dataset."""
    manifest_path = dataset / "manifest.json"
    gen_path = dataset / "generation_report.json"
    val_path = dataset / "validation_report.json"
    if not manifest_path.is_file() or not gen_path.is_file():
        typer.echo(f"Required manifest/generation_report missing under {dataset}.", err=True)
        raise typer.Exit(code=1)

    manifest = TaskDatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    gen = TaskGenerationReport.model_validate_json(gen_path.read_text(encoding="utf-8"))
    val = (
        TaskValidationReport.model_validate_json(val_path.read_text(encoding="utf-8"))
        if val_path.is_file()
        else None
    )

    out = {
        "dataset_id": manifest.dataset_id,
        "source_scenes_dataset_id": manifest.source_scenes_dataset_id,
        "master_seed": manifest.master_seed,
        "generation_report": gen.model_dump(mode="json"),
        "validation_report": val.model_dump(mode="json") if val else None,
    }
    typer.echo(json.dumps(out, indent=2))


@app.command("generate-twins")
def generate_twins(
    dataset: Path = typer.Option(
        Path("datasets/phase03_benchmark"),
        "--dataset",
        help="Path to validated Phase 03 benchmark task dataset.",
    ),
    count: int = typer.Option(100, "--count", "-n", min=1, help="Target accepted twin pair count."),
    seed: int = typer.Option(42, "--seed", "-s", min=0, help="Master random seed."),
    output: Path = typer.Option(
        Path("datasets/phase04_twins"),
        "--output",
        "-o",
        help="Output twin dataset directory.",
    ),
    overwrite: bool = typer.Option(
        False,
        "--overwrite",
        help="Allow overwriting an existing non-empty output directory.",
    ),
) -> None:
    """Generate, independently validate, and export counterfactual & appearance twin pairs."""
    try:
        manifest, gen_report, val_report = generate_twin_dataset(
            tasks_dataset_dir=dataset,
            output_dir=output,
            count=count,
            master_seed=seed,
            overwrite=overwrite,
        )
    except (TwinGenerationError, ValueError, FileNotFoundError) as exc:
        typer.echo(f"Twin generation failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Twin Dataset ID: {manifest.dataset_id}")
    typer.echo(f"Output directory: {output}")
    typer.echo(
        f"Accepted pairs: {gen_report.accepted_count}/{gen_report.requested_count} | "
        f"Candidates: {gen_report.total_candidates} | Rejected: {gen_report.rejected_count} | "
        f"Disagreements: {gen_report.solver_disagreement_count}"
    )
    typer.echo(
        f"Duration: gen={gen_report.generation_duration_seconds:.2f}s, "
        f"val={val_report.validation_duration_seconds:.2f}s"
    )
    typer.echo(f"Category distribution: {gen_report.category_distribution}")
    typer.echo(f"Operator distribution: {gen_report.operator_distribution}")


@app.command("validate-twins")
def validate_twins(
    dataset: Path = typer.Option(
        ...,
        "--dataset",
        help="Path to Phase 04 counterfactual twin dataset directory.",
    ),
) -> None:
    """Independently recompute and validate all invariants of a twin dataset."""
    try:
        report = validate_twin_dataset(dataset)
    except (FileNotFoundError, ValueError) as exc:
        typer.echo(f"Twin validation error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Twin Dataset ID: {report.dataset_id}")
    typer.echo(
        f"Status: {'PASSED' if report.passed else 'FAILED'} | "
        f"Valid: {report.valid_pairs}/{report.total_pairs} | "
        f"Invalid: {report.invalid_pairs} | "
        f"Disagreements: {report.solver_disagreement_count} | "
        f"Duration: {report.validation_duration_seconds:.2f}s"
    )
    if report.failure_reasons:
        typer.echo(f"Failure reasons: {report.failure_reasons}", err=True)
    if not report.passed:
        raise typer.Exit(code=1)


@app.command("mutation-test")
def mutation_test(
    dataset: Path = typer.Option(
        Path("datasets/phase04_twins"),
        "--dataset",
        help="Path to Phase 04 counterfactual twin dataset directory.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Optional path to write JSON mutation report.",
    ),
) -> None:
    """Run the Mutation Validation Laboratory and report mutation score & control rate."""
    try:
        report = run_mutation_laboratory(dataset, output_path=output)
    except (FileNotFoundError, ValueError) as exc:
        typer.echo(f"Mutation laboratory failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Dataset ID: {report.dataset_id}")
    typer.echo(
        f"Experiments: {report.total_experiments} | Applicable: {report.applicable_mutations} | "
        f"Killed: {report.killed} | Survived: {report.survived} | "
        f"Equivalent: {report.equivalent} | Errors: {report.execution_errors}"
    )
    typer.echo(
        f"Mutation score: {report.mutation_score:.4f} | "
        f"Controls: {report.control_count} | "
        f"False rejections: {report.control_false_rejections} "
        f"(rate={report.control_false_rejection_rate:.4f}) | "
        f"Duration: {report.duration_seconds:.2f}s"
    )
    typer.echo(f"Category breakdown: {report.category_breakdown}")
    if output is not None:
        typer.echo(f"Report written to: {output}")


@app.command("twin-stats")
def twin_stats(
    dataset: Path = typer.Option(
        ...,
        "--dataset",
        help="Path to Phase 04 counterfactual twin dataset directory.",
    ),
) -> None:
    """Display generation and validation statistics for a twin dataset."""
    manifest_path = dataset / "manifest.json"
    gen_path = dataset / "generation_report.json"
    val_path = dataset / "validation_report.json"
    if not manifest_path.is_file() or not gen_path.is_file():
        typer.echo(f"Required manifest/generation_report missing under {dataset}.", err=True)
        raise typer.Exit(code=1)

    manifest = TwinDatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    gen = TwinGenerationReport.model_validate_json(gen_path.read_text(encoding="utf-8"))
    val = (
        TwinValidationReport.model_validate_json(val_path.read_text(encoding="utf-8"))
        if val_path.is_file()
        else None
    )
    typer.echo(
        json.dumps(
            {
                "dataset_id": manifest.dataset_id,
                "source_tasks_dataset_id": manifest.source_tasks_dataset_id,
                "master_seed": manifest.master_seed,
                "generation_report": gen.model_dump(mode="json"),
                "validation_report": val.model_dump(mode="json") if val else None,
            },
            indent=2,
        )
    )


@app.command("inspect-pair")
def inspect_pair(
    dataset: Path = typer.Option(
        ...,
        "--dataset",
        help="Path to Phase 04 counterfactual twin dataset directory.",
    ),
    pair_id: str = typer.Option(
        ...,
        "--pair-id",
        help="Opaque pair identifier to inspect.",
    ),
) -> None:
    """Display full internal metadata for a single counterfactual twin pair."""
    pairs_path = dataset / "pairs.jsonl"
    if not pairs_path.is_file():
        typer.echo(f"Pairs file not found: {pairs_path}", err=True)
        raise typer.Exit(code=1)

    found: CounterfactualPairRecord | None = None
    for line in pairs_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = CounterfactualPairRecord.model_validate_json(line)
        if rec.pair_id == pair_id:
            found = rec
            break

    if found is None:
        typer.echo(f"Pair {pair_id!r} not found in {pairs_path}.", err=True)
        raise typer.Exit(code=1)

    typer.echo(found.model_dump_json(indent=2))


def _resolve_db_path(db: Path | None) -> Path:
    if db is not None:
        return db
    return load_config().paths.sqlite_path


@app.command()
def providers(
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit provider capability & boolean credential status as JSON.",
    ),
) -> None:
    """List multimodal providers, SDK availability, and boolean credential status."""
    statuses = list_provider_statuses()
    if json_output:
        typer.echo(json.dumps([s.model_dump(mode="json") for s in statuses], indent=2))
        return

    for s in statuses:
        cred_label = (
            "configured"
            if s.credentials_configured
            else f"missing ({s.env_var_name})"
        )
        if s.provider == ProviderName.MOCK:
            cred_label = "ready (local test mock)"
        typer.echo(
            f"{s.provider.value:10s} | kind={s.execution_kind.value:4s} | "
            f"sdk={s.sdk_installed} | image={s.supports_images} | creds={cred_label}"
        )


@app.command()
def evaluate(
    dataset: Path = typer.Option(
        Path("datasets/phase03_benchmark"),
        "--dataset",
        help="Path to validated Phase 03 benchmark dataset.",
    ),
    provider: ProviderName = typer.Option(
        ...,
        "--provider",
        help="Provider adapter: anthropic, gemini, openai, or mock.",
    ),
    model: str = typer.Option(
        ...,
        "--model",
        help="Explicit model identifier (e.g. claude-sonnet-4-20250514 or mock-vision-v1).",
    ),
    count: int = typer.Option(20, "--count", "-n", min=1, help="Number of tasks to sample."),
    mode: ModeSelection = typer.Option(
        ModeSelection.IMAGE,
        "--mode",
        help="Evaluation modality: image, question_only, or both (ablation).",
    ),
    strategy: SamplingStrategy = typer.Option(
        SamplingStrategy.BALANCED,
        "--strategy",
        help="Stratified sampling allocation: balanced or proportional.",
    ),
    seed: int = typer.Option(42, "--seed", "-s", min=0, help="Deterministic sampling seed."),
    max_requests: int = typer.Option(
        40, "--max-requests", min=1, help="Hard request cap (includes retries)."
    ),
    max_output_tokens: int = typer.Option(
        256, "--max-output-tokens", min=16, max=4096, help="Output token cap per request."
    ),
    concurrency: int = typer.Option(
        2, "--concurrency", min=1, max=16, help="Bounded worker concurrency."
    ),
    timeout: float = typer.Option(
        45.0, "--timeout", min=1.0, help="Per-request timeout in seconds."
    ),
    retries: int = typer.Option(
        2, "--retries", min=0, max=5, help="Bounded retries for transient errors."
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print planned calls and budget check without invoking any model API.",
    ),
    db: Path | None = typer.Option(
        None, "--db", help="SQLite experiment database path (defaults to config paths.sqlite_path)."
    ),
    family: list[QuestionFamily] | None = typer.Option(
        None, "--family", help="Optional question family filter."
    ),
    difficulty: list[int] | None = typer.Option(
        None, "--difficulty", help="Optional scene difficulty filter (1..5)."
    ),
    topology: list[str] | None = typer.Option(
        None, "--topology", help="Optional topology family filter."
    ),
    answer_type: list[AnswerType] | None = typer.Option(
        None, "--answer-type", help="Optional answer type filter."
    ),
) -> None:
    """Evaluate a multimodal or mock provider on a stratified Phase 03 benchmark sample."""
    try:
        sampled = sample_benchmark_tasks(
            dataset,
            count=count,
            seed=seed,
            strategy=strategy,
            question_families=family,
            difficulties=difficulty,
            topologies=topology,
            answer_types=answer_type,
        )
        adapter = create_provider(provider)
        budget = BudgetConfig(
            max_requests=max_requests,
            max_output_tokens=max_output_tokens,
            max_concurrency=concurrency,
            timeout_seconds=timeout,
            max_retries=retries,
            dry_run=dry_run,
        )
        store = ExperimentStore(_resolve_db_path(db))
        result = run_evaluation(
            dataset_dir=dataset,
            sampled=sampled,
            provider=adapter,
            model=model,
            mode_selection=mode,
            budget=budget,
            store=store,
        )
    except (FileNotFoundError, ValueError, ProviderError) as exc:
        typer.echo(f"Evaluation error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if isinstance(result, DryRunPlan):
        typer.echo("[DRY-RUN] No API requests made.")
        typer.echo(result.model_dump_json(indent=2))
        if not result.budget_sufficient:
            typer.echo("Warning: planned_api_calls exceeds --max-requests budget.", err=True)
            raise typer.Exit(code=1)
        return

    typer.echo(
        f"Experiment ID: {result.experiment_id} | Kind: {result.execution_kind.value.upper()} | "
        f"Status: {result.status.value}"
    )
    typer.echo(
        f"Provider: {result.provider.value} | Requested: {result.requested_model} | "
        f"Returned: {result.returned_model or 'N/A'}"
    )
    typer.echo(
        f"Requests attempted: {result.requests_attempted} (ok={result.requests_succeeded}, "
        f"fail={result.requests_failed}, retries={result.retries_used})"
    )


@app.command("evaluate-twins")
def evaluate_twins(
    dataset: Path = typer.Option(
        Path("datasets/phase04_twins"),
        "--dataset",
        help="Path to validated Phase 04 counterfactual twin dataset.",
    ),
    provider: ProviderName = typer.Option(
        ...,
        "--provider",
        help="Provider adapter: anthropic, gemini, openai, or mock.",
    ),
    model: str = typer.Option(
        ...,
        "--model",
        help="Explicit model identifier.",
    ),
    pairs: int = typer.Option(
        20, "--pairs", "-n", min=1, help="Number of complete twin pairs to sample."
    ),
    strategy: SamplingStrategy = typer.Option(
        SamplingStrategy.BALANCED,
        "--strategy",
        help="Stratified sampling allocation: balanced or proportional.",
    ),
    seed: int = typer.Option(42, "--seed", "-s", min=0, help="Deterministic sampling seed."),
    max_requests: int = typer.Option(
        40, "--max-requests", min=1, help="Hard request cap (includes retries)."
    ),
    max_output_tokens: int = typer.Option(
        256, "--max-output-tokens", min=16, max=4096, help="Output token cap per request."
    ),
    concurrency: int = typer.Option(
        2, "--concurrency", min=1, max=16, help="Bounded worker concurrency."
    ),
    timeout: float = typer.Option(
        45.0, "--timeout", min=1.0, help="Per-request timeout in seconds."
    ),
    retries: int = typer.Option(
        2, "--retries", min=0, max=5, help="Bounded retries for transient errors."
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Print planned calls and budget check without invoking any model API.",
    ),
    db: Path | None = typer.Option(
        None, "--db", help="SQLite experiment database path (defaults to config paths.sqlite_path)."
    ),
    category: list[PairCategory] | None = typer.Option(
        None, "--category", help="Optional pair category filter."
    ),
    operator: list[InterventionOperator] | None = typer.Option(
        None, "--operator", help="Optional intervention operator filter."
    ),
    family: list[QuestionFamily] | None = typer.Option(
        None, "--family", help="Optional question family filter."
    ),
    difficulty: list[int] | None = typer.Option(
        None, "--difficulty", help="Optional scene difficulty filter (1..5)."
    ),
) -> None:
    """Evaluate complete counterfactual twin pairs while preserving task isolation."""
    try:
        sampled = sample_twin_pairs(
            dataset,
            pair_count=pairs,
            seed=seed,
            strategy=strategy,
            pair_categories=category,
            intervention_operators=operator,
            question_families=family,
            difficulties=difficulty,
        )
        adapter = create_provider(provider)
        budget = BudgetConfig(
            max_requests=max_requests,
            max_output_tokens=max_output_tokens,
            max_concurrency=concurrency,
            timeout_seconds=timeout,
            max_retries=retries,
            dry_run=dry_run,
        )
        store = ExperimentStore(_resolve_db_path(db))
        result = run_evaluation(
            dataset_dir=dataset,
            sampled=sampled,
            provider=adapter,
            model=model,
            mode_selection=ModeSelection.IMAGE,
            budget=budget,
            store=store,
        )
    except (FileNotFoundError, ValueError, ProviderError) as exc:
        typer.echo(f"Twin evaluation error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    if isinstance(result, DryRunPlan):
        typer.echo("[DRY-RUN] No API requests made.")
        typer.echo(result.model_dump_json(indent=2))
        if not result.budget_sufficient:
            typer.echo("Warning: planned_api_calls exceeds --max-requests budget.", err=True)
            raise typer.Exit(code=1)
        return

    typer.echo(
        f"Experiment ID: {result.experiment_id} | Kind: {result.execution_kind.value.upper()} | "
        f"Status: {result.status.value}"
    )
    typer.echo(
        f"Pairs: {len(sampled.pairs)} | Unique tasks: {len(sampled.selected_tasks)} | "
        f"Attempted: {result.requests_attempted} (ok={result.requests_succeeded}, "
        f"fail={result.requests_failed})"
    )


@app.command()
def experiments(
    db: Path | None = typer.Option(
        None, "--db", help="SQLite experiment database path."
    ),
    live_only: bool = typer.Option(
        False, "--live-only", help="Exclude MOCK experiments from listing."
    ),
    json_output: bool = typer.Option(
        False, "--json", help="Emit experiments as JSON."
    ),
) -> None:
    """List persisted evaluation experiments stored in SQLite."""
    store = ExperimentStore(_resolve_db_path(db))
    rows = store.list_experiments(include_mock=not live_only)
    if json_output:
        typer.echo(json.dumps([r.model_dump(mode="json") for r in rows], indent=2))
        return
    if not rows:
        typer.echo("No experiments recorded.")
        return
    for r in rows:
        typer.echo(
            f"{r.experiment_id} | {r.execution_kind.value.upper():4s} | "
            f"{r.provider.value:9s} | {r.requested_model} | "
            f"status={r.status.value} | dataset={r.dataset_id} | "
            f"ok={r.requests_succeeded}/{r.requests_attempted}"
        )


@app.command()
def report(
    experiment: str = typer.Option(..., "--experiment", help="Experiment ID to export."),
    output: Path = typer.Option(
        Path("reports/evaluation_report"),
        "--output",
        "-o",
        help="Output directory for portable JSON/CSV/Markdown report artifacts.",
    ),
    db: Path | None = typer.Option(None, "--db", help="SQLite experiment database path."),
) -> None:
    """Generate portable research analytics reports for a persisted experiment."""
    store = ExperimentStore(_resolve_db_path(db))
    try:
        written = generate_experiment_report(
            experiment_id=experiment, store=store, output_dir=output
        )
    except ValueError as exc:
        typer.echo(f"Report generation error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Report artifacts written under: {output}")
    for key, p in written.items():
        typer.echo(f"  - {key}: {p}")


@app.command()
def resume(
    experiment: str = typer.Option(..., "--experiment", help="Experiment ID to resume."),
    max_requests: int | None = typer.Option(
        None,
        "--max-requests",
        min=1,
        help="Optional updated request budget for the resumed run.",
    ),
    db: Path | None = typer.Option(None, "--db", help="SQLite experiment database path."),
) -> None:
    """Resume an incomplete or budget-exhausted experiment without duplicating completed tasks."""
    store = ExperimentStore(_resolve_db_path(db))
    try:
        updated = resume_experiment(
            experiment_id=experiment, store=store, max_requests=max_requests
        )
    except (FileNotFoundError, ValueError, ProviderError) as exc:
        typer.echo(f"Resume error: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(
        f"Experiment ID: {updated.experiment_id} | Status: {updated.status.value} | "
        f"Attempted total: {updated.requests_attempted} (ok={updated.requests_succeeded}, "
        f"fail={updated.requests_failed})"
    )


@app.command()
def reproduce(
    profile: str = typer.Option(
        "quick",
        "--profile",
        "-p",
        help="Execution profile: 'quick' (fast demo) or 'full' (submitted benchmark scale).",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Target workspace directory (defaults to artifacts/repro_<profile>).",
    ),
    seed: int = typer.Option(42, "--seed", "-s", min=0, help="Master random seed."),
    with_mock: bool = typer.Option(
        True,
        "--with-mock/--no-mock",
        help="Run deterministic MockProvider evaluation + report export (zero external API keys).",
    ),
    overwrite: bool = typer.Option(
        False,
        "--overwrite",
        help="Allow overwriting an existing non-empty reproduction directory.",
    ),
) -> None:
    """Reproduce scenes, benchmark tasks, counterfactual twins, validation, and reports offline."""
    prof = profile.strip().lower()
    if prof not in {"quick", "full"}:
        typer.echo(f"Invalid profile {profile!r}. Choose 'quick' or 'full'.", err=True)
        raise typer.Exit(code=1)

    target_root = output if output is not None else Path("artifacts") / f"repro_{prof}"
    if target_root.exists() and any(target_root.iterdir()):
        if not overwrite:
            typer.echo(
                f"Output directory {target_root} already exists and is non-empty. "
                "Pass --overwrite.",
                err=True,
            )
            raise typer.Exit(code=1)
        shutil.rmtree(target_root)

    scenes_dir = target_root / "datasets" / "scenes"
    tasks_dir = target_root / "datasets" / "benchmark"
    twins_dir = target_root / "datasets" / "twins"
    reports_dir = target_root / "reports"
    db_path = target_root / "experiments" / "repro.db"

    if prof == "quick":
        n_scenes, n_tasks, n_twins, mock_tasks, mock_pairs, contact = 12, 60, 20, 10, 8, False
    else:
        n_scenes, n_tasks, n_twins, mock_tasks, mock_pairs, contact = 30, 300, 100, 20, 20, True

    typer.echo(
        f"Running FlowTrace reproduction profile={prof!r} seed={seed} -> {target_root}"
    )

    scene_manifest = generate_scene_dataset(
        output_dir=scenes_dir,
        count=n_scenes,
        master_seed=seed,
        difficulty="mixed",
        topology="all",
        theme="engineering",
        overwrite=True,
        contact_sheet=contact,
    )
    task_manifest, task_gen, task_val = generate_benchmark_tasks(
        scenes_dir=scenes_dir,
        output_dir=tasks_dir,
        count=n_tasks,
        master_seed=seed,
        overwrite=True,
    )
    twin_manifest, twin_gen, twin_val = generate_twin_dataset(
        tasks_dataset_dir=tasks_dir,
        output_dir=twins_dir,
        count=n_twins,
        master_seed=seed,
        overwrite=True,
    )
    mut_report = run_mutation_laboratory(
        twins_dir,
        output_path=reports_dir / "mutation_report.json",
    )

    mock_summary: dict[str, Any] | None = None
    if with_mock:
        store = ExperimentStore(db_path)
        sampled_tasks = sample_benchmark_tasks(tasks_dir, count=mock_tasks, seed=seed)
        exp_bmk = run_evaluation(
            dataset_dir=tasks_dir,
            sampled=sampled_tasks,
            provider=MockProvider(),
            model="mock-vision-v1",
            mode_selection=ModeSelection.BOTH,
            budget=BudgetConfig(max_requests=mock_tasks * 2, backoff_base_seconds=0.0),
            store=store,
        )
        sampled_twins = sample_twin_pairs(twins_dir, pair_count=mock_pairs, seed=seed)
        exp_twin = run_evaluation(
            dataset_dir=twins_dir,
            sampled=sampled_twins,
            provider=MockProvider(),
            model="mock-twin-v1",
            mode_selection=ModeSelection.IMAGE,
            budget=BudgetConfig(max_requests=mock_pairs * 2, backoff_base_seconds=0.0),
            store=store,
        )
        generate_experiment_report(
            experiment_id=exp_bmk.experiment_id,
            store=store,
            output_dir=reports_dir / "mock_benchmark_report",
        )
        generate_experiment_report(
            experiment_id=exp_twin.experiment_id,
            store=store,
            output_dir=reports_dir / "mock_twin_report",
        )
        mock_summary = {
            "benchmark_experiment_id": exp_bmk.experiment_id,
            "twin_experiment_id": exp_twin.experiment_id,
            "execution_kind": "MOCK (offline infrastructure check only)",
        }

    summary = {
        "profile": prof,
        "master_seed": seed,
        "scenes": {
            "dataset_id": scene_manifest.dataset_id,
            "accepted": scene_manifest.summary_metrics.accepted_count,
        },
        "benchmark": {
            "dataset_id": task_manifest.dataset_id,
            "checksums": task_manifest.checksums,
            "candidate_accounting": (
                task_gen.candidate_accounting.model_dump()
                if task_gen.candidate_accounting
                else None
            ),
            "validation_passed": task_val.passed,
            "valid_tasks": task_val.valid_tasks,
        },
        "twins": {
            "dataset_id": twin_manifest.dataset_id,
            "checksums": twin_manifest.checksums,
            "accepted_pairs": twin_gen.accepted_count,
            "validation_passed": twin_val.passed,
            "valid_pairs": twin_val.valid_pairs,
        },
        "mutation_lab": {
            "total_experiments": mut_report.total_experiments,
            "applicable_mutations": mut_report.applicable_mutations,
            "killed": mut_report.killed,
            "mutation_score": mut_report.mutation_score,
            "control_false_rejections": mut_report.control_false_rejections,
        },
        "mock_reports": mock_summary,
    }
    reports_dir.mkdir(parents=True, exist_ok=True)
    summary_path = target_root / "reproduction_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    typer.echo(
        f"Scenes: {scene_manifest.summary_metrics.accepted_count} | "
        f"Tasks: {task_val.valid_tasks}/{task_gen.total_candidates} candidates | "
        f"Twins: {twin_val.valid_pairs} | Mutation score: {mut_report.mutation_score:.4f} "
        f"({mut_report.killed}/{mut_report.applicable_mutations})"
    )
    typer.echo(f"Reproduction summary written to: {summary_path}")
