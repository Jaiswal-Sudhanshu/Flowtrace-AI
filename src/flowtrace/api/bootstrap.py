"""Automatic SQLite bootstrap restoring verified sanitized submission experiments."""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path
from typing import Any

from flowtrace.config import FlowTraceConfig
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.schemas.evaluation import (
    BudgetConfig,
    EvaluationMode,
    ExecutionKind,
    ExperimentRecord,
    ExperimentStatus,
    FailureCategory,
    ResponseStatus,
    SamplingConfig,
    SelectedTaskEntry,
    TaskOutcomeRecord,
)
from flowtrace.schemas.question import BenchmarkTaskRecord


def _default_submission_dir() -> Path:
    env_dir = os.environ.get("FLOWTRACE_SUBMISSION_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    cwd_sub = Path("submission")
    if cwd_sub.is_dir():
        return cwd_sub
    return Path(__file__).resolve().parents[3] / "submission"


def _should_auto_restore(cfg: FlowTraceConfig) -> bool:
    flag = os.environ.get("FLOWTRACE_AUTO_RESTORE_SUBMISSION", "").strip().lower()
    if flag in {"0", "false", "no"}:
        return False
    if flag in {"1", "true", "yes"}:
        return True
    return cfg.environment != "test"


def bootstrap_historical_experiments(
    cfg: FlowTraceConfig,
    store: ExperimentStore,
    *,
    submission_dir: Path | None = None,
) -> bool:
    """Restore genuine sanitized Gemini Stage A record into an empty DB if artifacts exist."""
    if not _should_auto_restore(cfg):
        return False

    if store.list_experiments(include_mock=True):
        return False

    sub_dir = submission_dir if submission_dir is not None else _default_submission_dir()
    exp_dir = sub_dir / "experiments"
    summary_path = exp_dir / "gemini_stage_a_experiment_summary.json"
    csv_path = exp_dir / "gemini_stage_a_task_results.csv"
    failures_path = exp_dir / "gemini_stage_a_failure_cases.json"
    tasks_path = cfg.paths.datasets_dir / "phase03_benchmark" / "tasks.jsonl"

    if not summary_path.is_file() or not csv_path.is_file() or not tasks_path.is_file():
        return False

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    exp_record = ExperimentRecord.model_validate(summary["experiment"])
    sampling_cfg = SamplingConfig.model_validate(summary["sampling_config"])

    task_map: dict[str, BenchmarkTaskRecord] = {}
    for line in tasks_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = BenchmarkTaskRecord.model_validate_json(line)
        task_map[rec.task_id] = rec

    selected_entries: list[SelectedTaskEntry] = []
    for idx, tid in enumerate(sampling_cfg.selected_task_ids):
        rec = task_map.get(tid)
        if rec is None:
            return False
        selected_entries.append(
            SelectedTaskEntry(
                task_id=rec.task_id,
                presentation_index=idx,
                scene_id=rec.scene_id,
                pair_id=None,
                pair_role="single",
                question_family=rec.question_family,
                scene_difficulty=rec.scene_difficulty,
                topology_family=rec.topology_family,
                answer_type=rec.answer_type,
                reasoning_depth=rec.complexity.reasoning_depth,
                branch_count=rec.complexity.branch_count,
                pair_category=None,
                intervention_operator=None,
                image_path=rec.image_path,
                question=rec.question,
                reference_answer=rec.reference_answer,
            )
        )

    raw_by_key: dict[tuple[str, str], str] = {}
    if failures_path.is_file():
        for fcase in json.loads(failures_path.read_text(encoding="utf-8")):
            if fcase.get("raw_response") is not None:
                raw_by_key[(fcase["task_id"], fcase["evaluation_mode"])] = fcase["raw_response"]

    budget_cfg = BudgetConfig(
        max_requests=max(1, exp_record.requests_attempted),
        max_output_tokens=256,
        max_concurrency=1,
        timeout_seconds=45.0,
        max_retries=0,
    )

    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        csv_rows = list(csv.DictReader(fh))

    if len(csv_rows) != exp_record.requests_attempted:
        return False

    store.create_experiment(
        experiment=exp_record.model_copy(update={"status": ExperimentStatus.RUNNING}),
        sampling_config=sampling_cfg,
        budget_config=budget_cfg,
        selected_tasks=selected_entries,
        pairs=[],
        source_dataset_id="ds_b0c206b6a40c",
    )

    for row in csv_rows:
        tid = row["task_id"]
        mode = EvaluationMode(row["evaluation_mode"])
        parsed_ans: Any = (
            json.loads(row["parsed_answer"]) if row.get("parsed_answer") else None
        )
        fail_cat_raw = (row.get("failure_category") or "").strip()
        fail_cat = FailureCategory(fail_cat_raw) if fail_cat_raw else None
        err_reason = (row.get("error_reason") or "").strip() or None
        is_correct = row["is_correct"].strip().lower() == "true"
        is_valid = row["is_valid_format"].strip().lower() == "true"
        cost_raw = (row.get("estimated_cost_usd") or "").strip()
        cost_val = float(cost_raw) if cost_raw and cost_raw.lower() != "unknown" else None

        outcome = TaskOutcomeRecord(
            experiment_id=exp_record.experiment_id,
            task_id=tid,
            evaluation_mode=mode,
            status=ResponseStatus(row["status"]),
            provider=exp_record.provider,
            requested_model=exp_record.requested_model,
            returned_model=(row.get("returned_model") or "").strip() or exp_record.returned_model,
            raw_response=raw_by_key.get((tid, mode.value)),
            parsed_answer=parsed_ans,
            is_correct=is_correct,
            is_valid_format=is_valid,
            failure_category=fail_cat,
            error_reason=err_reason,
            latency_ms=float(row["latency_ms"]),
            input_tokens=int(row["input_tokens"]) if row.get("input_tokens") else None,
            output_tokens=int(row["output_tokens"]) if row.get("output_tokens") else None,
            retry_count=int(row.get("retry_count") or 0),
            estimated_cost_usd=cost_val,
            execution_kind=ExecutionKind(row["execution_kind"]),
            timestamp_utc=exp_record.updated_at_utc,
        )
        succeeded = 1 if outcome.status != ResponseStatus.API_FAILURE else 0
        store.record_task_outcome(
            outcome,
            requests_attempted_delta=1,
            requests_succeeded_delta=succeeded,
            requests_failed_delta=1 - succeeded,
            retries_used_delta=outcome.retry_count,
        )

    store.update_experiment_status(
        exp_record.experiment_id,
        ExperimentStatus.COMPLETED,
        returned_model=exp_record.returned_model,
    )
    return True
