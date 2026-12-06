"""Portable CSV, JSON, and Markdown research report generator."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from flowtrace.evaluation.analytics import compute_experiment_analytics
from flowtrace.evaluation.metrics import MetricRatio
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.schemas.evaluation import (
    ExecutionKind,
    ExperimentAnalyticsReport,
    SamplingConfig,
    SelectedTaskEntry,
    TaskOutcomeRecord,
)


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def _fmt_ratio(mr: MetricRatio) -> str:
    if mr.value is None or mr.denominator == 0:
        return f"N/A ({mr.numerator}/{mr.denominator})"
    return f"{mr.value * 100.0:.1f}% ({mr.numerator}/{mr.denominator})"


def _build_markdown_report(
    report: ExperimentAnalyticsReport,
    *,
    dataset_validation_note: str,
) -> str:
    exp = report.experiment
    is_mock = exp.execution_kind == ExecutionKind.MOCK
    banner = (
        "> **MOCK INFRASTRUCTURE RUN — DO NOT TREAT AS FRONTIER MODEL FINDINGS**\n"
        if is_mock
        else "> **LIVE MULTIMODAL EVALUATION EXPERIMENT**\n"
    )

    lines: list[str] = [
        f"# FlowTrace AI — Experiment Report (`{exp.experiment_id}`)",
        "",
        banner.strip(),
        "",
        "## 1. Research Objectives & Methodology",
        (
            "FlowTrace AI evaluates whether multimodal models genuinely parse visual component "
            "states, directed flow topology, and causal interventions rather than relying on "
            "linguistic shortcuts. Reference ground truth is computed deterministically via "
            "two independent solvers without LLM participation."
        ),
        "",
        "## 2. Experiment Configuration & Provenance",
        f"- **Execution Kind**: `{exp.execution_kind.value.upper()}`",
        f"- **Provider**: `{exp.provider.value}`",
        f"- **Requested Model**: `{exp.requested_model}`",
        f"- **Returned Model**: `{exp.returned_model or 'N/A'}`",
        f"- **Status**: `{exp.status.value}`",
        f"- **Dataset**: `{exp.dataset_id}` (`{exp.dataset_kind}`, "
        f"checksum `{exp.dataset_checksum}`)",
        f"- **Sampling**: `{report.sampling_config.strategy.value}`, seed=`{exp.sampling_seed}`, "
        f"selected tasks=`{len(report.sampling_config.selected_task_ids)}`, "
        f"selected pairs=`{len(report.sampling_config.selected_pair_ids)}`",
        f"- **Prompt Version / Hash**: `{exp.prompt_version}` / `{exp.prompt_hash}`",
        (
            f"- **Usage**: attempts=`{exp.requests_attempted}`, "
            f"succeeded=`{exp.requests_succeeded}`, failed=`{exp.requests_failed}`, "
            f"retries=`{exp.retries_used}`, "
            f"cost=`{exp.estimated_cost_usd if exp.estimated_cost_usd is not None else 'unknown'}`"
        ),
        "",
        "## 3. Dataset & Validator Verification Evidence",
        f"- {dataset_validation_note}",
        "",
        "## 4. Mode Performance Summary",
        (
            "| Mode | Valid Accuracy | End-to-End Accuracy | Completion Rate | "
            "Macro Family Acc | Invalid Rate | API Fail Rate | Mean Latency (ms) |"
        ),
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for mode_name, ms in report.mode_summaries.items():
        macro_s = (
            f"{ms.macro_family_accuracy * 100.0:.1f}%"
            if ms.macro_family_accuracy is not None
            else "N/A"
        )
        lat_s = f"{ms.mean_latency_ms:.1f}" if ms.mean_latency_ms is not None else "N/A"
        lines.append(
            f"| `{mode_name}` | "
            f"{_fmt_ratio(ms.valid_accuracy)} | "
            f"{_fmt_ratio(ms.end_to_end_accuracy)} | "
            f"{_fmt_ratio(ms.completion_rate)} | "
            f"{macro_s} | "
            f"{_fmt_ratio(ms.invalid_response_rate)} | "
            f"{_fmt_ratio(ms.api_failure_rate)} | "
            f"{lat_s} |"
        )

    if report.ablation is not None:
        ab = report.ablation
        gain_s = (
            f"{ab.visual_grounding_gain_pp:+.2f} pp"
            if ab.visual_grounding_gain_pp is not None
            else "N/A"
        )
        lines.extend(
            [
                "",
                "## 5. Image-Enabled vs. Question-Only Ablation",
                f"- **Matched Tasks**: `{ab.matched_task_count}` "
                f"(both valid: `{ab.matched_valid_both}`, "
                f"incomplete/failed: `{ab.incomplete_or_failed_count}`)",
                f"- **Image-Enabled Accuracy**: {_fmt_ratio(ab.image_accuracy)}",
                f"- **Question-Only Accuracy**: {_fmt_ratio(ab.question_only_accuracy)}",
                f"- **Visual Grounding Gain**: `{gain_s}`",
                (
                    f"- **Paired Agreement**: both correct=`{ab.both_correct}`, "
                    f"image-only correct=`{ab.image_only_correct}`, "
                    f"question-only correct=`{ab.question_only_correct}`, "
                    f"neither=`{ab.neither_correct}`"
                ),
            ]
        )

    if report.counterfactual is not None:
        cf = report.counterfactual
        pm = cf.pair_metrics
        lines.extend(
            [
                "",
                "## 6. Counterfactual Twin Evaluation Metrics",
                f"- **Total Sampled Pairs**: `{pm.total_pairs}` "
                f"(incomplete/failed pairs: `{cf.incomplete_pair_count}`)",
                f"- **Baseline Original Accuracy**: {_fmt_ratio(pm.baseline_accuracy)}",
                f"- **Semantic Twin Accuracy**: {_fmt_ratio(pm.semantic_twin_accuracy)}",
                f"- **Joint Pair Accuracy**: {_fmt_ratio(pm.joint_pair_accuracy)}",
                (
                    f"- **Conditional Counterfactual Accuracy**: "
                    f"{_fmt_ratio(pm.conditional_counterfactual_accuracy)}"
                ),
                (
                    f"- **Correct Answer-Change Rate**: "
                    f"{_fmt_ratio(pm.semantic_correct_change_rate)}"
                ),
                (
                    f"- **Incorrect Answer-Persistence Rate**: "
                    f"{_fmt_ratio(cf.incorrect_answer_persistence_rate)}"
                ),
                f"- **Appearance Robustness**: {_fmt_ratio(pm.appearance_robustness)}",
                (
                    f"- **Answer-Preserving Control Accuracy**: "
                    f"{_fmt_ratio(cf.answer_preserving_control_accuracy)}"
                ),
                (
                    f"- **Answer-Preserving Consistency**: "
                    f"{_fmt_ratio(pm.answer_preserving_consistency)}"
                ),
            ]
        )

    lines.extend(
        [
            "",
            "## 7. Failure Classification Summary",
            (
                "| Failure Category | Count |"
                if report.failure_counts
                else "No failures recorded in this experiment."
            ),
        ]
    )
    if report.failure_counts:
        lines.append("| :--- | :---: |")
        for k, cnt in report.failure_counts.items():
            lines.append(f"| `{k}` | {cnt} |")

    if report.representative_failures:
        lines.extend(["", "### Representative Failure Cases (Truncated Sample)"])
        for fc in report.representative_failures[:8]:
            lines.append(
                f"- **`{fc.failure_category.value}`** (`{fc.task_id}`, "
                f"`{fc.question_family.value}`, mode=`{fc.evaluation_mode.value}`, "
                f"image=`{fc.image_path}`): ref=`{fc.reference_answer}` vs "
                f"parsed=`{fc.parsed_answer}`"
            )

    lines.extend(
        [
            "",
            "## 8. Limitations & Reproduction",
            (
                "- FlowTrace evaluates simplified directed connectivity reasoning rather than "
                "physical hydraulic or thermodynamic simulation."
            ),
            (
                "- Positive image-minus-text grounding gain indicates reliance on visual input "
                "but does not alone prove full causal comprehension."
            ),
            (
                f"- Reproduce report export: `python -m flowtrace report "
                f"--experiment {exp.experiment_id} --output <dir>`"
            ),
        ]
    )
    return "\n".join(lines) + "\n"


def generate_experiment_report(
    *,
    experiment_id: str,
    store: ExperimentStore,
    output_dir: Path,
) -> dict[str, Path]:
    """Export complete JSON, CSV, and Markdown research artifacts for one experiment."""
    exp = store.get_experiment(experiment_id)
    if exp is None:
        raise ValueError(f"Experiment {experiment_id!r} not found.")
    cfgs = store.get_experiment_configs(experiment_id)
    if cfgs is None:
        raise ValueError(f"Configs missing for experiment {experiment_id!r}.")
    sampling_cfg: SamplingConfig = cfgs[0]
    selected_tasks: list[SelectedTaskEntry] = store.get_selected_tasks(experiment_id)
    outcomes: list[TaskOutcomeRecord] = store.get_outcomes(experiment_id)
    pairs = store.get_selected_pairs(experiment_id)

    analytics = compute_experiment_analytics(
        experiment=exp,
        sampling_config=sampling_cfg,
        selected_tasks=selected_tasks,
        outcomes=outcomes,
        pairs=pairs,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}

    summary_path = output_dir / "experiment_summary.json"
    summary_path.write_text(analytics.model_dump_json(indent=2), encoding="utf-8")
    written["experiment_summary_json"] = summary_path

    # Per-task CSV
    tasks_by_id = {t.task_id: t for t in selected_tasks}
    task_rows: list[dict[str, Any]] = []
    for o in outcomes:
        t = tasks_by_id.get(o.task_id)
        task_rows.append(
            {
                "experiment_id": o.experiment_id,
                "execution_kind": o.execution_kind.value,
                "provider": o.provider.value,
                "requested_model": o.requested_model,
                "returned_model": o.returned_model or "",
                "task_id": o.task_id,
                "pair_id": t.pair_id if t else "",
                "evaluation_mode": o.evaluation_mode.value,
                "question_family": t.question_family.value if t else "",
                "scene_difficulty": t.scene_difficulty if t else "",
                "topology_family": t.topology_family if t else "",
                "answer_type": t.answer_type.value if t else "",
                "status": o.status.value,
                "is_correct": o.is_correct,
                "is_valid_format": o.is_valid_format,
                "reference_answer": json.dumps(t.reference_answer) if t else "",
                "parsed_answer": json.dumps(o.parsed_answer) if o.parsed_answer is not None else "",
                "failure_category": o.failure_category.value if o.failure_category else "",
                "error_reason": o.error_reason or "",
                "latency_ms": o.latency_ms,
                "input_tokens": o.input_tokens if o.input_tokens is not None else "",
                "output_tokens": o.output_tokens if o.output_tokens is not None else "",
                "retry_count": o.retry_count,
                "estimated_cost_usd": (
                    o.estimated_cost_usd if o.estimated_cost_usd is not None else "unknown"
                ),
            }
        )
    task_csv_path = output_dir / "task_results.csv"
    _write_csv(
        task_csv_path,
        list(task_rows[0].keys())
        if task_rows
        else ["experiment_id", "task_id", "evaluation_mode", "status"],
        task_rows,
    )
    written["task_results_csv"] = task_csv_path

    # Model comparison CSV across all persisted experiments in DB
    all_exps = store.list_experiments(include_mock=True)
    comp_rows: list[dict[str, Any]] = []
    for e_rec in all_exps:
        e_cfgs = store.get_experiment_configs(e_rec.experiment_id)
        if e_cfgs is None:
            continue
        e_analytics = (
            analytics
            if e_rec.experiment_id == experiment_id
            else compute_experiment_analytics(
                experiment=e_rec,
                sampling_config=e_cfgs[0],
                selected_tasks=store.get_selected_tasks(e_rec.experiment_id),
                outcomes=store.get_outcomes(e_rec.experiment_id),
                pairs=store.get_selected_pairs(e_rec.experiment_id),
            )
        )
        for m_name, ms in e_analytics.mode_summaries.items():
            comp_rows.append(
                {
                    "experiment_id": e_rec.experiment_id,
                    "execution_kind": e_rec.execution_kind.value,
                    "provider": e_rec.provider.value,
                    "requested_model": e_rec.requested_model,
                    "dataset_id": e_rec.dataset_id,
                    "mode": m_name,
                    "valid_accuracy": ms.valid_accuracy.value,
                    "valid_num": ms.valid_accuracy.numerator,
                    "valid_den": ms.valid_accuracy.denominator,
                    "end_to_end_accuracy": ms.end_to_end_accuracy.value,
                    "macro_family_accuracy": ms.macro_family_accuracy,
                    "mean_latency_ms": ms.mean_latency_ms,
                    "estimated_cost_usd": (
                        ms.estimated_cost_usd if ms.estimated_cost_usd is not None else "unknown"
                    ),
                }
            )
    comp_csv_path = output_dir / "model_comparison.csv"
    _write_csv(
        comp_csv_path,
        list(comp_rows[0].keys()) if comp_rows else ["experiment_id", "execution_kind", "provider"],
        comp_rows,
    )
    written["model_comparison_csv"] = comp_csv_path

    # Question family metrics CSV & JSON
    qf_rows = [
        {
            "question_family": fam,
            "mode": m_name,
            "numerator": mr.numerator,
            "denominator": mr.denominator,
            "accuracy": mr.value,
        }
        for fam, mmap in analytics.by_question_family.items()
        for m_name, mr in mmap.items()
    ]
    qf_csv = output_dir / "question_family_metrics.csv"
    _write_csv(
        qf_csv,
        ["question_family", "mode", "numerator", "denominator", "accuracy"],
        qf_rows,
    )
    qf_json = output_dir / "question_family_metrics.json"
    qf_json.write_text(
        json.dumps(
            {
                k: {m: r.model_dump(mode="json") for m, r in v.items()}
                for k, v in analytics.by_question_family.items()
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    written["question_family_metrics_csv"] = qf_csv
    written["question_family_metrics_json"] = qf_json

    # Difficulty metrics CSV & JSON
    diff_rows = [
        {
            "difficulty": diff,
            "mode": m_name,
            "numerator": mr.numerator,
            "denominator": mr.denominator,
            "accuracy": mr.value,
        }
        for diff, mmap in analytics.by_difficulty.items()
        for m_name, mr in mmap.items()
    ]
    diff_csv = output_dir / "difficulty_metrics.csv"
    _write_csv(
        diff_csv,
        ["difficulty", "mode", "numerator", "denominator", "accuracy"],
        diff_rows,
    )
    diff_json = output_dir / "difficulty_metrics.json"
    diff_json.write_text(
        json.dumps(
            {
                k: {m: r.model_dump(mode="json") for m, r in v.items()}
                for k, v in analytics.by_difficulty.items()
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    written["difficulty_metrics_csv"] = diff_csv
    written["difficulty_metrics_json"] = diff_json

    cf_json = output_dir / "counterfactual_metrics.json"
    cf_json.write_text(
        analytics.counterfactual.model_dump_json(indent=2)
        if analytics.counterfactual is not None
        else "null\n",
        encoding="utf-8",
    )
    written["counterfactual_metrics_json"] = cf_json

    ab_json = output_dir / "ablation_metrics.json"
    ab_json.write_text(
        analytics.ablation.model_dump_json(indent=2)
        if analytics.ablation is not None
        else "null\n",
        encoding="utf-8",
    )
    written["ablation_metrics_json"] = ab_json

    fail_json = output_dir / "failure_cases.json"
    fail_json.write_text(
        json.dumps(
            [f.model_dump(mode="json") for f in analytics.representative_failures],
            indent=2,
        ),
        encoding="utf-8",
    )
    written["failure_cases_json"] = fail_json

    val_path = Path(sampling_cfg.dataset_path) / "validation_report.json"
    val_note = (
        f"Validation report present at `{val_path.as_posix()}`."
        if val_path.is_file()
        else "Source dataset validation report path not found on disk."
    )
    md_path = output_dir / "research_report.md"
    md_path.write_text(
        _build_markdown_report(analytics, dataset_validation_note=val_note),
        encoding="utf-8",
    )
    written["research_report_md"] = md_path

    return written
