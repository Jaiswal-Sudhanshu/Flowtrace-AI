"""Transactional SQLite persistence layer for reproducible experiment provenance."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from flowtrace.schemas.counterfactual import CounterfactualPairRecord
from flowtrace.schemas.evaluation import (
    BudgetConfig,
    EvaluationMode,
    ExecutionKind,
    ExperimentRecord,
    ExperimentStatus,
    FailureCategory,
    ProviderName,
    ResponseStatus,
    SamplingConfig,
    SelectedTaskEntry,
    TaskOutcomeRecord,
)
from flowtrace.schemas.question import QuestionFamily

_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS dataset_provenance (
    dataset_id TEXT PRIMARY KEY,
    dataset_kind TEXT NOT NULL,
    dataset_path TEXT NOT NULL,
    dataset_checksum TEXT NOT NULL,
    source_dataset_id TEXT,
    recorded_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experiments (
    experiment_id TEXT PRIMARY KEY,
    execution_kind TEXT NOT NULL,
    provider TEXT NOT NULL,
    requested_model TEXT NOT NULL,
    returned_model TEXT,
    dataset_id TEXT NOT NULL,
    dataset_kind TEXT NOT NULL,
    dataset_checksum TEXT NOT NULL,
    modes_json TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    prompt_hash TEXT NOT NULL,
    sampling_seed INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_at_utc TEXT NOT NULL,
    updated_at_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS experiment_configs (
    experiment_id TEXT PRIMARY KEY REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    sampling_config_json TEXT NOT NULL,
    budget_config_json TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    prompt_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS selected_tasks (
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    task_id TEXT NOT NULL,
    presentation_index INTEGER NOT NULL,
    scene_id TEXT NOT NULL,
    pair_id TEXT,
    pair_role TEXT NOT NULL,
    question_family TEXT NOT NULL,
    scene_difficulty INTEGER NOT NULL,
    topology_family TEXT NOT NULL,
    answer_type TEXT NOT NULL,
    reasoning_depth INTEGER NOT NULL,
    branch_count INTEGER NOT NULL,
    pair_category TEXT,
    intervention_operator TEXT,
    image_path TEXT NOT NULL,
    question TEXT NOT NULL,
    reference_answer_json TEXT NOT NULL,
    PRIMARY KEY (experiment_id, task_id)
);

CREATE TABLE IF NOT EXISTS selected_pairs (
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    pair_id TEXT NOT NULL,
    pair_json TEXT NOT NULL,
    PRIMARY KEY (experiment_id, pair_id)
);

CREATE TABLE IF NOT EXISTS model_responses (
    response_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    task_id TEXT NOT NULL,
    evaluation_mode TEXT NOT NULL,
    returned_model TEXT,
    raw_response TEXT,
    parsed_answer_json TEXT,
    latency_ms REAL NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    retry_count INTEGER NOT NULL,
    estimated_cost_usd REAL,
    execution_kind TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    UNIQUE (experiment_id, task_id, evaluation_mode)
);

CREATE TABLE IF NOT EXISTS evaluation_outcomes (
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    task_id TEXT NOT NULL,
    evaluation_mode TEXT NOT NULL,
    status TEXT NOT NULL,
    is_correct INTEGER NOT NULL,
    is_valid_format INTEGER NOT NULL,
    failure_category TEXT,
    error_reason TEXT,
    updated_at_utc TEXT NOT NULL,
    PRIMARY KEY (experiment_id, task_id, evaluation_mode)
);

CREATE TABLE IF NOT EXISTS pair_outcomes (
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    pair_id TEXT NOT NULL,
    pair_category TEXT NOT NULL,
    intervention_operator TEXT NOT NULL,
    original_task_id TEXT NOT NULL,
    twin_task_id TEXT NOT NULL,
    orig_status TEXT NOT NULL,
    twin_status TEXT NOT NULL,
    orig_correct INTEGER NOT NULL,
    twin_correct INTEGER NOT NULL,
    answer_changed INTEGER,
    changed_correctly INTEGER,
    pair_complete INTEGER NOT NULL,
    failure_category TEXT,
    PRIMARY KEY (experiment_id, pair_id)
);

CREATE TABLE IF NOT EXISTS api_errors (
    error_id INTEGER PRIMARY KEY AUTOINCREMENT,
    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    task_id TEXT NOT NULL,
    evaluation_mode TEXT NOT NULL,
    attempt_number INTEGER NOT NULL,
    error_category TEXT NOT NULL,
    error_message TEXT NOT NULL,
    retryable INTEGER NOT NULL,
    timestamp_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usage_stats (
    experiment_id TEXT PRIMARY KEY REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    requests_attempted INTEGER NOT NULL DEFAULT 0,
    requests_succeeded INTEGER NOT NULL DEFAULT 0,
    requests_failed INTEGER NOT NULL DEFAULT 0,
    retries_used INTEGER NOT NULL DEFAULT 0,
    total_input_tokens INTEGER,
    total_output_tokens INTEGER,
    estimated_cost_usd REAL,
    updated_at_utc TEXT NOT NULL
);
"""


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


class ExperimentStore:
    """SQLite persistence layer for reproducible FlowTrace evaluations."""

    def __init__(self, db_path: Path | str = Path("experiments/flowtrace.db")) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)

    def create_experiment(
        self,
        *,
        experiment: ExperimentRecord,
        sampling_config: SamplingConfig,
        budget_config: BudgetConfig,
        selected_tasks: list[SelectedTaskEntry],
        pairs: list[CounterfactualPairRecord],
        source_dataset_id: str | None = None,
    ) -> None:
        """Persist a new experiment definition, configs, and sampled items atomically."""
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO dataset_provenance (
                    dataset_id, dataset_kind, dataset_path, dataset_checksum,
                    source_dataset_id, recorded_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(dataset_id) DO UPDATE SET
                    dataset_checksum = excluded.dataset_checksum,
                    dataset_path = excluded.dataset_path,
                    recorded_at_utc = excluded.recorded_at_utc
                """,
                (
                    experiment.dataset_id,
                    experiment.dataset_kind,
                    sampling_config.dataset_path,
                    experiment.dataset_checksum,
                    source_dataset_id,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO experiments (
                    experiment_id, execution_kind, provider, requested_model, returned_model,
                    dataset_id, dataset_kind, dataset_checksum, modes_json,
                    prompt_version, prompt_hash, sampling_seed, status,
                    created_at_utc, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment.experiment_id,
                    experiment.execution_kind.value,
                    experiment.provider.value,
                    experiment.requested_model,
                    experiment.returned_model,
                    experiment.dataset_id,
                    experiment.dataset_kind,
                    experiment.dataset_checksum,
                    json.dumps([m.value for m in experiment.modes]),
                    experiment.prompt_version,
                    experiment.prompt_hash,
                    experiment.sampling_seed,
                    experiment.status.value,
                    experiment.created_at_utc,
                    experiment.updated_at_utc,
                ),
            )
            conn.execute(
                """
                INSERT INTO experiment_configs (
                    experiment_id, sampling_config_json, budget_config_json,
                    prompt_version, prompt_hash
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    experiment.experiment_id,
                    sampling_config.model_dump_json(),
                    budget_config.model_dump_json(),
                    experiment.prompt_version,
                    experiment.prompt_hash,
                ),
            )
            conn.executemany(
                """
                INSERT INTO selected_tasks (
                    experiment_id, task_id, presentation_index, scene_id, pair_id, pair_role,
                    question_family, scene_difficulty, topology_family, answer_type,
                    reasoning_depth, branch_count, pair_category, intervention_operator,
                    image_path, question, reference_answer_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        experiment.experiment_id,
                        t.task_id,
                        t.presentation_index,
                        t.scene_id,
                        t.pair_id,
                        t.pair_role,
                        t.question_family.value,
                        t.scene_difficulty,
                        t.topology_family,
                        t.answer_type.value,
                        t.reasoning_depth,
                        t.branch_count,
                        t.pair_category.value if t.pair_category else None,
                        t.intervention_operator.value if t.intervention_operator else None,
                        t.image_path,
                        t.question,
                        json.dumps(t.reference_answer),
                    )
                    for t in selected_tasks
                ],
            )
            if pairs:
                conn.executemany(
                    "INSERT INTO selected_pairs (experiment_id, pair_id, pair_json) VALUES (?,?,?)",
                    [
                        (experiment.experiment_id, p.pair_id, p.model_dump_json())
                        for p in pairs
                    ],
                )
            conn.execute(
                """
                INSERT INTO usage_stats (
                    experiment_id, requests_attempted, requests_succeeded, requests_failed,
                    retries_used, total_input_tokens, total_output_tokens,
                    estimated_cost_usd, updated_at_utc
                ) VALUES (?, 0, 0, 0, 0, NULL, NULL, NULL, ?)
                """,
                (experiment.experiment_id, now),
            )

    def update_experiment_status(
        self,
        experiment_id: str,
        status: ExperimentStatus,
        *,
        returned_model: str | None = None,
    ) -> None:
        """Update experiment status and optionally returned_model timestamped atomically."""
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE experiments
                SET status = ?,
                    returned_model = COALESCE(?, returned_model),
                    updated_at_utc = ?
                WHERE experiment_id = ?
                """,
                (status.value, returned_model, now, experiment_id),
            )

    def record_api_error(
        self,
        *,
        experiment_id: str,
        task_id: str,
        evaluation_mode: EvaluationMode,
        attempt_number: int,
        error_category: ResponseStatus,
        error_message: str,
        retryable: bool,
    ) -> None:
        """Record a sanitized attempt-level API error in `api_errors`."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO api_errors (
                    experiment_id, task_id, evaluation_mode, attempt_number,
                    error_category, error_message, retryable, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    experiment_id,
                    task_id,
                    evaluation_mode.value,
                    attempt_number,
                    error_category.value,
                    error_message,
                    int(retryable),
                    _utc_now(),
                ),
            )

    def record_task_outcome(
        self,
        outcome: TaskOutcomeRecord,
        *,
        requests_attempted_delta: int,
        requests_succeeded_delta: int,
        requests_failed_delta: int,
        retries_used_delta: int,
    ) -> None:
        """Transactionally upsert a (task_id, evaluation_mode) outcome and usage totals."""
        parsed_json = (
            json.dumps(outcome.parsed_answer) if outcome.parsed_answer is not None else None
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO model_responses (
                    experiment_id, task_id, evaluation_mode, returned_model, raw_response,
                    parsed_answer_json, latency_ms, input_tokens, output_tokens, retry_count,
                    estimated_cost_usd, execution_kind, timestamp_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id, task_id, evaluation_mode) DO UPDATE SET
                    returned_model = excluded.returned_model,
                    raw_response = excluded.raw_response,
                    parsed_answer_json = excluded.parsed_answer_json,
                    latency_ms = excluded.latency_ms,
                    input_tokens = excluded.input_tokens,
                    output_tokens = excluded.output_tokens,
                    retry_count = model_responses.retry_count + excluded.retry_count,
                    estimated_cost_usd = excluded.estimated_cost_usd,
                    timestamp_utc = excluded.timestamp_utc
                """,
                (
                    outcome.experiment_id,
                    outcome.task_id,
                    outcome.evaluation_mode.value,
                    outcome.returned_model,
                    outcome.raw_response,
                    parsed_json,
                    outcome.latency_ms,
                    outcome.input_tokens,
                    outcome.output_tokens,
                    outcome.retry_count,
                    outcome.estimated_cost_usd,
                    outcome.execution_kind.value,
                    outcome.timestamp_utc,
                ),
            )
            conn.execute(
                """
                INSERT INTO evaluation_outcomes (
                    experiment_id, task_id, evaluation_mode, status, is_correct,
                    is_valid_format, failure_category, error_reason, updated_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id, task_id, evaluation_mode) DO UPDATE SET
                    status = excluded.status,
                    is_correct = excluded.is_correct,
                    is_valid_format = excluded.is_valid_format,
                    failure_category = excluded.failure_category,
                    error_reason = excluded.error_reason,
                    updated_at_utc = excluded.updated_at_utc
                """,
                (
                    outcome.experiment_id,
                    outcome.task_id,
                    outcome.evaluation_mode.value,
                    outcome.status.value,
                    int(outcome.is_correct),
                    int(outcome.is_valid_format),
                    outcome.failure_category.value if outcome.failure_category else None,
                    outcome.error_reason,
                    outcome.timestamp_utc,
                ),
            )
            conn.execute(
                """
                UPDATE usage_stats SET
                    requests_attempted = requests_attempted + ?,
                    requests_succeeded = requests_succeeded + ?,
                    requests_failed = requests_failed + ?,
                    retries_used = retries_used + ?,
                    total_input_tokens = CASE
                        WHEN ? IS NULL THEN total_input_tokens
                        ELSE COALESCE(total_input_tokens, 0) + ?
                    END,
                    total_output_tokens = CASE
                        WHEN ? IS NULL THEN total_output_tokens
                        ELSE COALESCE(total_output_tokens, 0) + ?
                    END,
                    estimated_cost_usd = CASE
                        WHEN ? IS NULL THEN estimated_cost_usd
                        ELSE COALESCE(estimated_cost_usd, 0.0) + ?
                    END,
                    updated_at_utc = ?
                WHERE experiment_id = ?
                """,
                (
                    requests_attempted_delta,
                    requests_succeeded_delta,
                    requests_failed_delta,
                    retries_used_delta,
                    outcome.input_tokens,
                    outcome.input_tokens,
                    outcome.output_tokens,
                    outcome.output_tokens,
                    outcome.estimated_cost_usd,
                    outcome.estimated_cost_usd,
                    outcome.timestamp_utc,
                    outcome.experiment_id,
                ),
            )
            if outcome.returned_model:
                conn.execute(
                    """
                    UPDATE experiments SET returned_model = COALESCE(returned_model, ?)
                    WHERE experiment_id = ?
                    """,
                    (outcome.returned_model, outcome.experiment_id),
                )

    def upsert_pair_outcomes(
        self, experiment_id: str, pair_rows: list[dict[str, Any]]
    ) -> None:
        """Persist derived pair-level outcomes atomically."""
        if not pair_rows:
            return
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO pair_outcomes (
                    experiment_id, pair_id, pair_category, intervention_operator,
                    original_task_id, twin_task_id, orig_status, twin_status,
                    orig_correct, twin_correct, answer_changed, changed_correctly,
                    pair_complete, failure_category
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(experiment_id, pair_id) DO UPDATE SET
                    orig_status = excluded.orig_status,
                    twin_status = excluded.twin_status,
                    orig_correct = excluded.orig_correct,
                    twin_correct = excluded.twin_correct,
                    answer_changed = excluded.answer_changed,
                    changed_correctly = excluded.changed_correctly,
                    pair_complete = excluded.pair_complete,
                    failure_category = excluded.failure_category
                """,
                [
                    (
                        experiment_id,
                        r["pair_id"],
                        r["pair_category"],
                        r["intervention_operator"],
                        r["original_task_id"],
                        r["twin_task_id"],
                        r["orig_status"],
                        r["twin_status"],
                        int(r["orig_correct"]),
                        int(r["twin_correct"]),
                        None if r["answer_changed"] is None else int(r["answer_changed"]),
                        None
                        if r["changed_correctly"] is None
                        else int(r["changed_correctly"]),
                        int(r["pair_complete"]),
                        r["failure_category"],
                    )
                    for r in pair_rows
                ],
            )

    def get_completed_keys(
        self, experiment_id: str
    ) -> set[tuple[str, EvaluationMode]]:
        """Return (task_id, evaluation_mode) keys already completed (excludes SKIPPED/transient)."""
        terminal_done = {
            ResponseStatus.CORRECT.value,
            ResponseStatus.INCORRECT.value,
            ResponseStatus.INVALID_FORMAT.value,
        }
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT task_id, evaluation_mode, status
                FROM evaluation_outcomes
                WHERE experiment_id = ?
                """,
                (experiment_id,),
            ).fetchall()
        return {
            (row["task_id"], EvaluationMode(row["evaluation_mode"]))
            for row in rows
            if row["status"] in terminal_done
        }

    def get_experiment(self, experiment_id: str) -> ExperimentRecord | None:
        """Fetch an ExperimentRecord joined with usage stats, or None if missing."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT e.*, u.requests_attempted, u.requests_succeeded, u.requests_failed,
                       u.retries_used, u.total_input_tokens, u.total_output_tokens,
                       u.estimated_cost_usd
                FROM experiments e
                LEFT JOIN usage_stats u ON e.experiment_id = u.experiment_id
                WHERE e.experiment_id = ?
                """,
                (experiment_id,),
            ).fetchone()
        if row is None:
            return None
        return _row_to_experiment(row)

    def list_experiments(
        self, *, include_mock: bool = True
    ) -> list[ExperimentRecord]:
        """List stored experiments newest-first, with explicit live vs. mock tagging."""
        query = """
            SELECT e.*, u.requests_attempted, u.requests_succeeded, u.requests_failed,
                   u.retries_used, u.total_input_tokens, u.total_output_tokens,
                   u.estimated_cost_usd
            FROM experiments e
            LEFT JOIN usage_stats u ON e.experiment_id = u.experiment_id
        """
        params: tuple[Any, ...] = ()
        if not include_mock:
            query += " WHERE e.execution_kind = ?"
            params = (ExecutionKind.LIVE.value,)
        query += " ORDER BY e.created_at_utc DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [_row_to_experiment(r) for r in rows]

    def get_experiment_configs(
        self, experiment_id: str
    ) -> tuple[SamplingConfig, BudgetConfig] | None:
        """Load stored SamplingConfig and BudgetConfig for an experiment."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM experiment_configs WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
        if row is None:
            return None
        return (
            SamplingConfig.model_validate_json(row["sampling_config_json"]),
            BudgetConfig.model_validate_json(row["budget_config_json"]),
        )

    def get_selected_tasks(self, experiment_id: str) -> list[SelectedTaskEntry]:
        """Load selected tasks ordered by deterministic presentation_index."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM selected_tasks
                WHERE experiment_id = ?
                ORDER BY presentation_index ASC
                """,
                (experiment_id,),
            ).fetchall()
        out: list[SelectedTaskEntry] = []
        for r in rows:
            out.append(
                SelectedTaskEntry(
                    presentation_index=r["presentation_index"],
                    task_id=r["task_id"],
                    scene_id=r["scene_id"],
                    pair_id=r["pair_id"],
                    pair_role=r["pair_role"],
                    question_family=QuestionFamily(r["question_family"]),
                    scene_difficulty=r["scene_difficulty"],
                    topology_family=r["topology_family"],
                    answer_type=r["answer_type"],
                    reasoning_depth=r["reasoning_depth"],
                    branch_count=r["branch_count"],
                    pair_category=r["pair_category"],
                    intervention_operator=r["intervention_operator"],
                    image_path=r["image_path"],
                    question=r["question"],
                    reference_answer=json.loads(r["reference_answer_json"]),
                )
            )
        return out

    def get_selected_pairs(self, experiment_id: str) -> list[CounterfactualPairRecord]:
        """Load persisted CounterfactualPairRecord items for a twin experiment."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT pair_json FROM selected_pairs WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchall()
        return [CounterfactualPairRecord.model_validate_json(r["pair_json"]) for r in rows]

    def get_outcomes(self, experiment_id: str) -> list[TaskOutcomeRecord]:
        """Load all persisted task-mode outcomes joined with response payloads."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT o.*, r.returned_model, r.raw_response, r.parsed_answer_json,
                       r.latency_ms, r.input_tokens, r.output_tokens, r.retry_count,
                       r.estimated_cost_usd, r.execution_kind, r.timestamp_utc,
                       e.provider, e.requested_model
                FROM evaluation_outcomes o
                JOIN model_responses r
                  ON o.experiment_id = r.experiment_id
                 AND o.task_id = r.task_id
                 AND o.evaluation_mode = r.evaluation_mode
                JOIN experiments e ON o.experiment_id = e.experiment_id
                WHERE o.experiment_id = ?
                ORDER BY o.task_id ASC, o.evaluation_mode ASC
                """,
                (experiment_id,),
            ).fetchall()
        out: list[TaskOutcomeRecord] = []
        for r in rows:
            parsed = (
                json.loads(r["parsed_answer_json"])
                if r["parsed_answer_json"] is not None
                else None
            )
            fail_cat = FailureCategory(r["failure_category"]) if r["failure_category"] else None
            out.append(
                TaskOutcomeRecord(
                    experiment_id=r["experiment_id"],
                    task_id=r["task_id"],
                    evaluation_mode=EvaluationMode(r["evaluation_mode"]),
                    execution_kind=ExecutionKind(r["execution_kind"]),
                    provider=ProviderName(r["provider"]),
                    requested_model=r["requested_model"],
                    returned_model=r["returned_model"],
                    status=ResponseStatus(r["status"]),
                    is_correct=bool(r["is_correct"]),
                    is_valid_format=bool(r["is_valid_format"]),
                    raw_response=r["raw_response"],
                    parsed_answer=parsed,
                    error_reason=r["error_reason"],
                    failure_category=fail_cat,
                    latency_ms=float(r["latency_ms"]),
                    input_tokens=r["input_tokens"],
                    output_tokens=r["output_tokens"],
                    retry_count=int(r["retry_count"]),
                    estimated_cost_usd=r["estimated_cost_usd"],
                    timestamp_utc=r["timestamp_utc"],
                )
            )
        return out


def _row_to_experiment(row: sqlite3.Row) -> ExperimentRecord:
    return ExperimentRecord(
        experiment_id=row["experiment_id"],
        execution_kind=ExecutionKind(row["execution_kind"]),
        provider=ProviderName(row["provider"]),
        requested_model=row["requested_model"],
        returned_model=row["returned_model"],
        dataset_id=row["dataset_id"],
        dataset_kind=row["dataset_kind"],
        dataset_checksum=row["dataset_checksum"],
        modes=[EvaluationMode(m) for m in json.loads(row["modes_json"])],
        prompt_version=row["prompt_version"],
        prompt_hash=row["prompt_hash"],
        sampling_seed=int(row["sampling_seed"]),
        status=ExperimentStatus(row["status"]),
        created_at_utc=row["created_at_utc"],
        updated_at_utc=row["updated_at_utc"],
        requests_attempted=int(row["requests_attempted"] or 0),
        requests_succeeded=int(row["requests_succeeded"] or 0),
        requests_failed=int(row["requests_failed"] or 0),
        retries_used=int(row["retries_used"] or 0),
        total_input_tokens=row["total_input_tokens"],
        total_output_tokens=row["total_output_tokens"],
        estimated_cost_usd=row["estimated_cost_usd"],
    )
