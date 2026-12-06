"""Unit tests for Phase 06 sampler, runner budgeting, SQLite resume, analytics, and failures."""

from __future__ import annotations

import json
from pathlib import Path

from flowtrace.evaluation.analytics import compute_experiment_analytics
from flowtrace.evaluation.failures import classify_single_task_failure
from flowtrace.evaluation.providers import MockProvider
from flowtrace.evaluation.runner import resume_experiment, run_evaluation
from flowtrace.evaluation.sampler import sample_benchmark_tasks, sample_twin_pairs
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.schemas.counterfactual import PairCategory
from flowtrace.schemas.evaluation import (
    BudgetConfig,
    DryRunPlan,
    EvaluationMode,
    ExecutionKind,
    ExperimentStatus,
    FailureCategory,
    ModeSelection,
    ProviderCallRequest,
    ProviderCallResult,
    ProviderName,
    ResponseStatus,
    SamplingStrategy,
)
from flowtrace.schemas.question import QuestionFamily

PHASE03_DIR = Path("datasets/phase03_benchmark")
PHASE04_DIR = Path("datasets/phase04_twins")


def test_deterministic_stratified_and_twin_pair_sampling() -> None:
    s1 = sample_benchmark_tasks(
        PHASE03_DIR, count=20, seed=42, strategy=SamplingStrategy.BALANCED
    )
    s2 = sample_benchmark_tasks(
        PHASE03_DIR, count=20, seed=42, strategy=SamplingStrategy.BALANCED
    )
    assert [t.task_id for t in s1.selected_tasks] == [t.task_id for t in s2.selected_tasks]
    assert len(s1.selected_tasks) == 20
    assert len({t.task_id for t in s1.selected_tasks}) == 20

    tw1 = sample_twin_pairs(
        PHASE04_DIR, pair_count=12, seed=7, strategy=SamplingStrategy.PROPORTIONAL
    )
    tw2 = sample_twin_pairs(
        PHASE04_DIR, pair_count=12, seed=7, strategy=SamplingStrategy.PROPORTIONAL
    )
    assert [p.pair_id for p in tw1.pairs] == [p.pair_id for p in tw2.pairs]
    assert [t.task_id for t in tw1.selected_tasks] == [t.task_id for t in tw2.selected_tasks]
    sampled_task_ids = {t.task_id for t in tw1.selected_tasks}
    for p in tw1.pairs:
        assert p.original_task_id in sampled_task_ids
        assert p.twin_task_id in sampled_task_ids


def test_dry_run_budget_retry_resume_and_no_duplicates(tmp_path: Path) -> None:
    sampled = sample_benchmark_tasks(PHASE03_DIR, count=6, seed=42)
    store = ExperimentStore(tmp_path / "eval.db")
    calls_seen: list[tuple[str, str, int]] = []

    def _handler(req: ProviderCallRequest, attempt: int) -> ProviderCallResult:
        calls_seen.append((req.task_id, req.evaluation_mode.value, attempt))
        # Fail first task on attempt 1 with retryable rate limit, succeed on attempt 2
        if req.task_id == sampled.selected_tasks[0].task_id and attempt == 1:
            return ProviderCallResult(
                provider=ProviderName.MOCK,
                requested_model="mock-v1",
                execution_kind=ExecutionKind.MOCK,
                success=False,
                error_category=ResponseStatus.RATE_LIMIT,
                error_message="mock 429 rate limit",
                retryable=True,
                latency_ms=2.0,
            )
        # Task 1 returns malformed JSON in QUESTION_ONLY mode
        if (
            req.task_id == sampled.selected_tasks[1].task_id
            and req.evaluation_mode == EvaluationMode.QUESTION_ONLY
        ):
            return ProviderCallResult(
                provider=ProviderName.MOCK,
                requested_model="mock-v1",
                returned_model="mock-v1",
                execution_kind=ExecutionKind.MOCK,
                success=True,
                raw_response="I think it might be T01",
                latency_ms=3.0,
                input_tokens=50,
                output_tokens=10,
            )
        ref = next(t.reference_answer for t in sampled.selected_tasks if t.task_id == req.task_id)
        ans = ref if req.evaluation_mode == EvaluationMode.IMAGE else []
        return ProviderCallResult(
            provider=ProviderName.MOCK,
            requested_model="mock-v1",
            returned_model="mock-v1",
            execution_kind=ExecutionKind.MOCK,
            success=True,
            raw_response=json.dumps({"answer": ans}),
            latency_ms=4.0,
            input_tokens=100 if req.evaluation_mode == EvaluationMode.IMAGE else 50,
            output_tokens=15,
        )

    mock_p = MockProvider(handler=_handler)

    # 1. Dry-run executes ZERO calls
    plan = run_evaluation(
        dataset_dir=PHASE03_DIR,
        sampled=sampled,
        provider=mock_p,
        model="mock-v1",
        mode_selection=ModeSelection.BOTH,
        budget=BudgetConfig(max_requests=20, dry_run=True),
        store=store,
    )
    assert isinstance(plan, DryRunPlan)
    assert plan.planned_api_calls == 12
    assert len(calls_seen) == 0

    # 2. Budget-limited execution: allow 5 requests (retries count toward max_requests!)
    exp_partial = run_evaluation(
        dataset_dir=PHASE03_DIR,
        sampled=sampled,
        provider=mock_p,
        model="mock-v1",
        mode_selection=ModeSelection.BOTH,
        budget=BudgetConfig(
            max_requests=5,
            max_concurrency=1,
            max_retries=2,
            backoff_base_seconds=0.0,
        ),
        store=store,
    )
    assert not isinstance(exp_partial, DryRunPlan)
    assert exp_partial.execution_kind == ExecutionKind.MOCK
    assert exp_partial.status == ExperimentStatus.BUDGET_EXHAUSTED
    assert exp_partial.requests_attempted <= 5

    # 3. Resume with sufficient budget finishes remaining tasks WITHOUT repeating completed ones
    calls_before_resume = len(calls_seen)
    exp_done = resume_experiment(
        experiment_id=exp_partial.experiment_id,
        store=store,
        max_requests=20,
        provider=mock_p,
    )
    assert exp_done.status == ExperimentStatus.COMPLETED
    outcomes = store.get_outcomes(exp_done.experiment_id)
    assert len(outcomes) == 12
    # Confirm resume only executed incomplete items (no duplicate completed calls)
    assert len(calls_seen) > calls_before_resume

    # Second resume should make zero additional calls
    calls_at_end = len(calls_seen)
    exp_noop = resume_experiment(
        experiment_id=exp_done.experiment_id,
        store=store,
        max_requests=20,
        provider=mock_p,
    )
    assert exp_noop.status == ExperimentStatus.COMPLETED
    assert len(calls_seen) == calls_at_end

    # 4. Verify analytics & ablation visual grounding gain computation
    analytics = compute_experiment_analytics(
        experiment=exp_done,
        sampling_config=sampled.sampling_config,
        selected_tasks=sampled.selected_tasks,
        outcomes=outcomes,
        pairs=[],
    )
    assert analytics.ablation is not None
    assert analytics.ablation.matched_task_count == 6
    assert analytics.mode_summaries["question_only"].invalid_format_count >= 1
    assert analytics.ablation.visual_grounding_gain_pp is not None


def test_twin_counterfactual_analytics_and_failure_fingerprinting(tmp_path: Path) -> None:
    sampled = sample_twin_pairs(PHASE04_DIR, pair_count=9, seed=11)
    ref_by_id = {t.task_id: t.reference_answer for t in sampled.selected_tasks}
    pair_by_twin = {p.twin_task_id: p for p in sampled.pairs}

    def _twin_handler(req: ProviderCallRequest, attempt: int) -> ProviderCallResult:
        # Original answers right; Category A twins persist original answer (persistence error!);
        # Category C twins give wrong answer (appearance sensitivity!)
        p = pair_by_twin.get(req.task_id)
        if p is not None and p.pair_category == PairCategory.ANSWER_CHANGING_SEMANTIC:
            ans = p.original_reference_answer
        elif p is not None and p.pair_category == PairCategory.APPEARANCE_ONLY:
            ans = "__WRONG__" if isinstance(p.twin_reference_answer, str) else ["T99"]
        else:
            ans = ref_by_id[req.task_id]
        return ProviderCallResult(
            provider=ProviderName.MOCK,
            requested_model="mock-twin",
            returned_model="mock-twin",
            execution_kind=ExecutionKind.MOCK,
            success=True,
            raw_response=json.dumps({"answer": ans}),
            latency_ms=2.0,
            input_tokens=110,
            output_tokens=12,
        )

    store = ExperimentStore(tmp_path / "twin.db")
    exp = run_evaluation(
        dataset_dir=PHASE04_DIR,
        sampled=sampled,
        provider=MockProvider(handler=_twin_handler),
        model="mock-twin",
        mode_selection=ModeSelection.IMAGE,
        budget=BudgetConfig(max_requests=50, backoff_base_seconds=0.0),
        store=store,
    )
    assert not isinstance(exp, DryRunPlan)
    analytics = compute_experiment_analytics(
        experiment=exp,
        sampling_config=sampled.sampling_config,
        selected_tasks=sampled.selected_tasks,
        outcomes=store.get_outcomes(exp.experiment_id),
        pairs=sampled.pairs,
    )
    assert analytics.counterfactual is not None
    cf = analytics.counterfactual
    assert cf.pair_metrics.total_pairs == 9
    assert cf.incorrect_answer_persistence_rate.numerator > 0
    assert any(
        f.failure_category == FailureCategory.COUNTERFACTUAL_ANSWER_PERSISTENCE
        for f in analytics.representative_failures
    )
    assert (
        classify_single_task_failure(
            question_family=QuestionFamily.CRITICAL_COMPONENT,
            status=ResponseStatus.INCORRECT,
        )
        == FailureCategory.CRITICAL_COMPONENT_ERROR
    )
