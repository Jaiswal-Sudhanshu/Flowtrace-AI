"""Budget-aware, resumable multimodal experiment runner."""

from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

from flowtrace.evaluation.failures import (
    classify_single_task_failure,
    derive_pair_outcome_rows,
)
from flowtrace.evaluation.parser import parse_model_response, score_parsed_answer
from flowtrace.evaluation.prompt import (
    PROMPT_VERSION,
    build_model_payload,
    compute_prompt_hash,
)
from flowtrace.evaluation.providers import (
    BaseModelProvider,
    ProviderCredentialError,
    create_provider,
)
from flowtrace.evaluation.sampler import SampledExperimentData
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.schemas.evaluation import (
    BudgetConfig,
    DryRunPlan,
    EvaluationMode,
    ExecutionKind,
    ExperimentRecord,
    ExperimentStatus,
    FailureCategory,
    ModeSelection,
    ProviderCallResult,
    ProviderName,
    ResponseStatus,
    SelectedTaskEntry,
    TaskOutcomeRecord,
)
from flowtrace.schemas.task import ModelFacingTask


def expand_modes(selection: ModeSelection) -> list[EvaluationMode]:
    """Expand ModeSelection into ordered EvaluationMode items."""
    if selection == ModeSelection.IMAGE:
        return [EvaluationMode.IMAGE]
    if selection == ModeSelection.QUESTION_ONLY:
        return [EvaluationMode.QUESTION_ONLY]
    return [EvaluationMode.IMAGE, EvaluationMode.QUESTION_ONLY]


def build_dry_run_plan(
    *,
    provider: BaseModelProvider,
    model: str,
    sampled: SampledExperimentData,
    modes: list[EvaluationMode],
    budget: BudgetConfig,
) -> DryRunPlan:
    """Construct an exact pre-execution plan & budget check without calling any API."""
    for m in modes:
        provider.validate_model(model, mode=m)
    caps = provider.get_capabilities()
    planned_calls = len(sampled.selected_tasks) * len(modes)
    cost_est = None
    cost_status = "unknown (pricing not configured)"
    if model in provider.pricing_table:
        cost_status = "configured (depends on actual runtime token counts)"
    return DryRunPlan(
        provider=provider.provider_name,
        requested_model=model,
        execution_kind=provider.execution_kind,
        dataset_id=sampled.dataset_id,
        dataset_kind=sampled.dataset_kind,
        dataset_checksum=sampled.dataset_checksum,
        sampling_strategy=sampled.sampling_config.strategy,
        sampling_seed=sampled.sampling_config.seed,
        selected_task_count=len(sampled.selected_tasks),
        selected_pair_count=len(sampled.pairs),
        modes=modes,
        planned_api_calls=planned_calls,
        max_requests=budget.max_requests,
        max_output_tokens=budget.max_output_tokens,
        budget_sufficient=planned_calls <= budget.max_requests,
        estimated_cost_usd=cost_est,
        cost_status=cost_status,
        credentials_configured=caps.credentials_configured,
        sdk_installed=caps.sdk_installed,
    )


class _BudgetTracker:
    """Thread-safe counter enforcing request and monetary limits (retries count)."""

    def __init__(self, budget: BudgetConfig) -> None:
        self._lock = threading.Lock()
        self.max_requests = budget.max_requests
        self.max_cost_usd = budget.max_estimated_cost_usd
        self.requests_used = 0
        self.cost_used_usd = 0.0
        self.exhausted = False

    def try_consume_request(self) -> bool:
        with self._lock:
            if self.exhausted or self.requests_used >= self.max_requests:
                self.exhausted = True
                return False
            if self.max_cost_usd is not None and self.cost_used_usd >= self.max_cost_usd:
                self.exhausted = True
                return False
            self.requests_used += 1
            return True

    def add_cost(self, amount: float | None) -> None:
        if amount is None:
            return
        with self._lock:
            self.cost_used_usd += amount
            if self.max_cost_usd is not None and self.cost_used_usd >= self.max_cost_usd:
                self.exhausted = True

    def abort_on_auth_error(self) -> None:
        """Stop queuing new requests after an authentication or permission error."""
        with self._lock:
            self.exhausted = True


def _is_fatal_auth_or_perm_error(res: ProviderCallResult) -> bool:
    if res.success or res.retryable:
        return False
    msg = (res.error_message or "").lower()
    return any(
        tok in msg
        for tok in (
            "authenticationerror",
            "permissiondeniederror",
            "api_key_invalid",
            "permission_denied",
            "unauthenticated",
            "not_found",
            "notfounderror",
            " 401 ",
            " 403 ",
            " 404 ",
        )
    )


def _execute_work_item(
    *,
    experiment_id: str,
    entry: SelectedTaskEntry,
    model_task: ModelFacingTask,
    dataset_dir: Path,
    mode: EvaluationMode,
    provider: BaseModelProvider,
    model: str,
    budget: BudgetConfig,
    tracker: _BudgetTracker,
    store: ExperimentStore,
    store_lock: threading.Lock,
) -> tuple[TaskOutcomeRecord, int, int, int, int]:
    """Execute one (task, mode) evaluation respecting budget, retries, and strict parsing."""
    payload = build_model_payload(
        model_task,
        dataset_dir=dataset_dir,
        evaluation_mode=mode,
        max_output_tokens=budget.max_output_tokens,
        timeout_seconds=budget.timeout_seconds,
    )

    attempts = 0
    retries_used = 0
    last_result: ProviderCallResult | None = None

    for attempt_idx in range(budget.max_retries + 1):
        if not tracker.try_consume_request():
            if last_result is None:
                outcome = TaskOutcomeRecord(
                    experiment_id=experiment_id,
                    task_id=entry.task_id,
                    evaluation_mode=mode,
                    execution_kind=provider.execution_kind,
                    provider=provider.provider_name,
                    requested_model=model,
                    status=ResponseStatus.SKIPPED,
                    is_correct=False,
                    is_valid_format=False,
                    error_reason="request_budget_exhausted",
                    failure_category=FailureCategory.EXECUTION_FAILURE,
                    latency_ms=0.0,
                    retry_count=retries_used,
                    timestamp_utc=datetime.now(UTC).isoformat(),
                )
                return outcome, attempts, 0, 0, retries_used
            break

        attempts += 1
        if attempt_idx > 0:
            retries_used += 1

        res = provider.invoke(payload, model=model)
        last_result = res
        tracker.add_cost(res.estimated_cost_usd)

        if res.success:
            break

        with store_lock:
            store.record_api_error(
                experiment_id=experiment_id,
                task_id=entry.task_id,
                evaluation_mode=mode,
                attempt_number=attempt_idx + 1,
                error_category=res.error_category or ResponseStatus.API_FAILURE,
                error_message=res.error_message or "unknown_api_error",
                retryable=res.retryable,
            )

        if _is_fatal_auth_or_perm_error(res):
            tracker.abort_on_auth_error()
            break
        if not res.retryable or attempt_idx >= budget.max_retries:
            break
        if budget.backoff_base_seconds > 0:
            time.sleep(budget.backoff_base_seconds * (2**attempt_idx))

    assert last_result is not None
    now = datetime.now(UTC).isoformat()

    if not last_result.success:
        status = last_result.error_category or ResponseStatus.API_FAILURE
        fail_cat = classify_single_task_failure(
            question_family=entry.question_family, status=status
        )
        outcome = TaskOutcomeRecord(
            experiment_id=experiment_id,
            task_id=entry.task_id,
            evaluation_mode=mode,
            execution_kind=provider.execution_kind,
            provider=provider.provider_name,
            requested_model=model,
            returned_model=last_result.returned_model,
            status=status,
            is_correct=False,
            is_valid_format=False,
            raw_response=last_result.raw_response,
            error_reason=last_result.error_message,
            failure_category=fail_cat,
            latency_ms=last_result.latency_ms,
            input_tokens=last_result.input_tokens,
            output_tokens=last_result.output_tokens,
            retry_count=retries_used,
            estimated_cost_usd=last_result.estimated_cost_usd,
            timestamp_utc=now,
        )
        return outcome, attempts, 0, 1, retries_used

    parsed = parse_model_response(last_result.raw_response, entry.answer_type)
    if not parsed.valid:
        status = ResponseStatus.INVALID_FORMAT
        is_correct = False
        fail_cat = FailureCategory.INVALID_RESPONSE_FORMAT
        err_reason = parsed.error_reason
    else:
        is_correct = score_parsed_answer(
            entry.answer_type, parsed.parsed_answer, entry.reference_answer
        )
        status = ResponseStatus.CORRECT if is_correct else ResponseStatus.INCORRECT
        fail_cat = classify_single_task_failure(
            question_family=entry.question_family, status=status
        )
        err_reason = None

    outcome = TaskOutcomeRecord(
        experiment_id=experiment_id,
        task_id=entry.task_id,
        evaluation_mode=mode,
        execution_kind=provider.execution_kind,
        provider=provider.provider_name,
        requested_model=model,
        returned_model=last_result.returned_model,
        status=status,
        is_correct=is_correct,
        is_valid_format=parsed.valid,
        raw_response=last_result.raw_response,
        parsed_answer=parsed.parsed_answer,
        error_reason=err_reason,
        failure_category=fail_cat,
        latency_ms=last_result.latency_ms,
        input_tokens=last_result.input_tokens,
        output_tokens=last_result.output_tokens,
        retry_count=retries_used,
        estimated_cost_usd=last_result.estimated_cost_usd,
        timestamp_utc=now,
    )
    return outcome, attempts, 1, 0, retries_used


def _execute_pending_work(
    *,
    experiment_id: str,
    dataset_dir: Path,
    selected_tasks: list[SelectedTaskEntry],
    model_facing_by_id: dict[str, ModelFacingTask],
    modes: list[EvaluationMode],
    provider: BaseModelProvider,
    model: str,
    budget: BudgetConfig,
    store: ExperimentStore,
) -> ExperimentRecord:
    """Run all incomplete (task_id, mode) pairs within budget and persist outcomes."""
    completed = store.get_completed_keys(experiment_id)
    work_items: list[tuple[SelectedTaskEntry, EvaluationMode]] = [
        (entry, mode)
        for entry in selected_tasks
        for mode in modes
        if (entry.task_id, mode) not in completed
    ]

    store.update_experiment_status(experiment_id, ExperimentStatus.RUNNING)
    tracker = _BudgetTracker(budget)
    store_lock = threading.Lock()

    if work_items:
        with ThreadPoolExecutor(max_workers=budget.max_concurrency) as pool:
            futures = [
                pool.submit(
                    _execute_work_item,
                    experiment_id=experiment_id,
                    entry=entry,
                    model_task=model_facing_by_id[entry.task_id],
                    dataset_dir=dataset_dir,
                    mode=mode,
                    provider=provider,
                    model=model,
                    budget=budget,
                    tracker=tracker,
                    store=store,
                    store_lock=store_lock,
                )
                for entry, mode in work_items
            ]
            for fut in as_completed(futures):
                outcome, att, succ, fail, ret = fut.result()
                with store_lock:
                    store.record_task_outcome(
                        outcome,
                        requests_attempted_delta=att,
                        requests_succeeded_delta=succ,
                        requests_failed_delta=fail,
                        retries_used_delta=ret,
                    )

    # Refresh pair outcomes if dataset is a twin dataset
    pairs = store.get_selected_pairs(experiment_id)
    if pairs and EvaluationMode.IMAGE in modes:
        all_outcomes = store.get_outcomes(experiment_id)
        img_map = {
            o.task_id: o for o in all_outcomes if o.evaluation_mode == EvaluationMode.IMAGE
        }
        pair_rows = derive_pair_outcome_rows(pairs, img_map)
        store.upsert_pair_outcomes(experiment_id, pair_rows)

    still_completed = store.get_completed_keys(experiment_id)
    expected_total = len(selected_tasks) * len(modes)
    final_status = (
        ExperimentStatus.COMPLETED
        if len(still_completed) >= expected_total
        else (
            ExperimentStatus.BUDGET_EXHAUSTED
            if tracker.exhausted
            else ExperimentStatus.COMPLETED
        )
    )
    store.update_experiment_status(experiment_id, final_status)
    updated = store.get_experiment(experiment_id)
    assert updated is not None
    return updated


def run_evaluation(
    *,
    dataset_dir: Path,
    sampled: SampledExperimentData,
    provider: BaseModelProvider,
    model: str,
    mode_selection: ModeSelection,
    budget: BudgetConfig,
    store: ExperimentStore,
    experiment_id: str | None = None,
) -> ExperimentRecord | DryRunPlan:
    """Run or dry-run a reproducible benchmark/twin evaluation experiment."""
    modes = expand_modes(mode_selection)
    plan = build_dry_run_plan(
        provider=provider,
        model=model,
        sampled=sampled,
        modes=modes,
        budget=budget,
    )
    if budget.dry_run:
        return plan

    caps = provider.get_capabilities()
    if provider.execution_kind == ExecutionKind.LIVE and not caps.credentials_configured:
        raise ProviderCredentialError(
            f"Credentials missing for provider {provider.provider_name.value!r} "
            f"({caps.env_var_name}). Refusing to fall back to mock."
        )

    prefix = "mock" if provider.execution_kind == ExecutionKind.MOCK else "exp"
    exp_id = experiment_id or f"{prefix}_{uuid.uuid4().hex[:12]}"
    now = datetime.now(UTC).isoformat()
    exp_record = ExperimentRecord(
        experiment_id=exp_id,
        execution_kind=provider.execution_kind,
        provider=provider.provider_name,
        requested_model=model,
        dataset_id=sampled.dataset_id,
        dataset_kind=sampled.dataset_kind,
        dataset_checksum=sampled.dataset_checksum,
        modes=modes,
        prompt_version=PROMPT_VERSION,
        prompt_hash=compute_prompt_hash(),
        sampling_seed=sampled.sampling_config.seed,
        status=ExperimentStatus.PLANNED,
        created_at_utc=now,
        updated_at_utc=now,
    )
    store.create_experiment(
        experiment=exp_record,
        sampling_config=sampled.sampling_config,
        budget_config=budget,
        selected_tasks=sampled.selected_tasks,
        pairs=sampled.pairs,
        source_dataset_id=sampled.source_dataset_id,
    )
    return _execute_pending_work(
        experiment_id=exp_id,
        dataset_dir=dataset_dir,
        selected_tasks=sampled.selected_tasks,
        model_facing_by_id=sampled.model_facing_by_id,
        modes=modes,
        provider=provider,
        model=model,
        budget=budget,
        store=store,
    )


def resume_experiment(
    *,
    experiment_id: str,
    store: ExperimentStore,
    max_requests: int | None = None,
    provider: BaseModelProvider | None = None,
) -> ExperimentRecord:
    """Resume a previously stored experiment without duplicating completed tasks."""
    exp = store.get_experiment(experiment_id)
    if exp is None:
        raise ValueError(f"Experiment {experiment_id!r} not found in SQLite store.")
    cfgs = store.get_experiment_configs(experiment_id)
    if cfgs is None:
        raise ValueError(f"Experiment configs missing for {experiment_id!r}.")
    sampling_cfg, budget_cfg = cfgs
    if max_requests is not None:
        budget_cfg = budget_cfg.model_copy(update={"max_requests": max_requests})

    resolved_provider = provider or create_provider(ProviderName(exp.provider))
    if exp.execution_kind == ExecutionKind.LIVE:
        caps = resolved_provider.get_capabilities()
        if not caps.credentials_configured:
            raise ProviderCredentialError(
                f"Credentials missing for provider {exp.provider.value!r} ({caps.env_var_name})."
            )

    dataset_dir = Path(sampling_cfg.dataset_path)
    from flowtrace.evaluation.sampler import _load_model_tasks_checked

    model_map = _load_model_tasks_checked(dataset_dir / "model_tasks.jsonl")
    selected_tasks = store.get_selected_tasks(experiment_id)
    return _execute_pending_work(
        experiment_id=experiment_id,
        dataset_dir=dataset_dir,
        selected_tasks=selected_tasks,
        model_facing_by_id=model_map,
        modes=exp.modes,
        provider=resolved_provider,
        model=exp.requested_model,
        budget=budget_cfg,
        store=store,
    )
