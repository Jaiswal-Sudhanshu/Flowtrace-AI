"""Research analytics, grouped metrics, visual grounding ablation, and clustered bootstrap."""

from __future__ import annotations

import statistics
from typing import Literal

from flowtrace.evaluation.failures import (
    derive_pair_outcome_rows,
    extract_representative_failures,
)
from flowtrace.evaluation.metrics import (
    MetricRatio,
    ModelPredictionRecord,
    _ratio,
    compute_pair_evaluation_metrics,
)
from flowtrace.schemas.counterfactual import CounterfactualPairRecord, PairCategory
from flowtrace.schemas.evaluation import (
    AblationMetrics,
    BootstrapInterval,
    CounterfactualAnalyticsSummary,
    EvaluationMode,
    ExperimentAnalyticsReport,
    ExperimentRecord,
    ModeMetricsSummary,
    ResponseStatus,
    SamplingConfig,
    SelectedTaskEntry,
    TaskOutcomeRecord,
)
from flowtrace.seed import SeedContext


def _bootstrap_cluster_interval(
    clusters: list[tuple[int, int]],
    *,
    seed: int,
    unit: Literal["scene", "pair"],
    resamples: int = 500,
    scale: float = 1.0,
) -> BootstrapInterval | None:
    """Compute clustered percentile 95% CI when >= 5 independent clusters exist."""
    n_clusters = len(clusters)
    if n_clusters < 5:
        return None
    total_num = sum(c[0] for c in clusters)
    total_den = sum(c[1] for c in clusters)
    if total_den <= 0:
        return None

    rng = SeedContext(seed).python_rng(f"bootstrap_{unit}")
    estimates: list[float] = []
    for _ in range(resamples):
        b_num = 0
        b_den = 0
        for _ in range(n_clusters):
            cn, cd = clusters[rng.randrange(n_clusters)]
            b_num += cn
            b_den += cd
        if b_den > 0:
            estimates.append(round((b_num / b_den) * scale, 4))

    if len(estimates) < 20:
        return None
    estimates.sort()
    lo_idx = max(0, int(0.025 * len(estimates)))
    hi_idx = min(len(estimates) - 1, int(0.975 * len(estimates)))
    point = round((total_num / total_den) * scale, 4)
    return BootstrapInterval(
        estimate=point,
        ci_lower=estimates[lo_idx],
        ci_upper=estimates[hi_idx],
        cluster_count=n_clusters,
        bootstrap_resamples=len(estimates),
        cluster_unit=unit,
    )


def _compute_mode_summary(
    mode: EvaluationMode,
    mode_outcomes: list[TaskOutcomeRecord],
    tasks_by_id: dict[str, SelectedTaskEntry],
    *,
    seed: int,
) -> ModeMetricsSummary:
    total_attempted = len(mode_outcomes)
    valid_completed = sum(1 for o in mode_outcomes if o.is_valid_format)
    correct_count = sum(1 for o in mode_outcomes if o.is_correct)
    incorrect_count = sum(1 for o in mode_outcomes if o.status == ResponseStatus.INCORRECT)
    invalid_fmt = sum(1 for o in mode_outcomes if o.status == ResponseStatus.INVALID_FORMAT)
    api_fail = sum(1 for o in mode_outcomes if o.status == ResponseStatus.API_FAILURE)
    timeout_cnt = sum(1 for o in mode_outcomes if o.status == ResponseStatus.TIMEOUT)
    rate_limit_cnt = sum(1 for o in mode_outcomes if o.status == ResponseStatus.RATE_LIMIT)
    skipped_cnt = sum(1 for o in mode_outcomes if o.status == ResponseStatus.SKIPPED)
    any_api_err = api_fail + timeout_cnt + rate_limit_cnt

    fam_num_den: dict[str, list[int]] = {}
    scene_clusters: dict[str, list[int]] = {}
    latencies: list[float] = []
    in_tokens: list[int] = []
    out_tokens: list[int] = []
    costs: list[float] = []

    for o in mode_outcomes:
        t = tasks_by_id.get(o.task_id)
        if t is not None:
            pair = fam_num_den.setdefault(t.question_family.value, [0, 0])
            pair[1] += 1
            if o.is_correct:
                pair[0] += 1
            sc_pair = scene_clusters.setdefault(t.scene_id, [0, 0])
            sc_pair[1] += 1
            if o.is_correct:
                sc_pair[0] += 1
        if o.latency_ms > 0.0:
            latencies.append(o.latency_ms)
        if o.input_tokens is not None:
            in_tokens.append(o.input_tokens)
        if o.output_tokens is not None:
            out_tokens.append(o.output_tokens)
        if o.estimated_cost_usd is not None:
            costs.append(o.estimated_cost_usd)

    fam_rates = [nd[0] / nd[1] for nd in fam_num_den.values() if nd[1] > 0]
    macro_fam = round(sum(fam_rates) / len(fam_rates), 4) if fam_rates else None
    ci = _bootstrap_cluster_interval(
        [(v[0], v[1]) for v in scene_clusters.values()],
        seed=seed,
        unit="scene",
    )

    return ModeMetricsSummary(
        mode=mode,
        total_attempted=total_attempted,
        valid_completed=valid_completed,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        invalid_format_count=invalid_fmt,
        api_failure_count=api_fail,
        timeout_count=timeout_cnt,
        rate_limit_count=rate_limit_cnt,
        skipped_count=skipped_cnt,
        valid_accuracy=_ratio(correct_count, valid_completed),
        end_to_end_accuracy=_ratio(correct_count, total_attempted),
        completion_rate=_ratio(valid_completed, total_attempted),
        invalid_response_rate=_ratio(invalid_fmt, total_attempted),
        api_failure_rate=_ratio(any_api_err, total_attempted),
        macro_family_accuracy=macro_fam,
        mean_latency_ms=round(statistics.mean(latencies), 2) if latencies else None,
        median_latency_ms=round(statistics.median(latencies), 2) if latencies else None,
        total_input_tokens=sum(in_tokens) if in_tokens else None,
        total_output_tokens=sum(out_tokens) if out_tokens else None,
        estimated_cost_usd=round(sum(costs), 6) if costs else None,
        accuracy_ci=ci,
    )


def _compute_ablation(
    outcomes_by_mode: dict[EvaluationMode, dict[str, TaskOutcomeRecord]],
    tasks_by_id: dict[str, SelectedTaskEntry],
    *,
    seed: int,
) -> AblationMetrics | None:
    if EvaluationMode.IMAGE not in outcomes_by_mode or (
        EvaluationMode.QUESTION_ONLY not in outcomes_by_mode
    ):
        return None
    img_map = outcomes_by_mode[EvaluationMode.IMAGE]
    txt_map = outcomes_by_mode[EvaluationMode.QUESTION_ONLY]
    shared_ids = sorted(set(img_map.keys()) & set(txt_map.keys()))
    if not shared_ids:
        return None

    matched_valid = 0
    img_only = 0
    txt_only = 0
    both_ok = 0
    neither_ok = 0
    incomplete = 0
    img_corr = 0
    txt_corr = 0
    scene_gain_clusters: dict[str, list[int]] = {}

    for tid in shared_ids:
        oi = img_map[tid]
        ot = txt_map[tid]
        if not (oi.is_valid_format and ot.is_valid_format):
            incomplete += 1
        else:
            matched_valid += 1
        if oi.is_correct:
            img_corr += 1
        if ot.is_correct:
            txt_corr += 1
        if oi.is_correct and ot.is_correct:
            both_ok += 1
        elif oi.is_correct and not ot.is_correct:
            img_only += 1
        elif ot.is_correct and not oi.is_correct:
            txt_only += 1
        else:
            neither_ok += 1

        t = tasks_by_id.get(tid)
        if t is not None:
            sc_pair = scene_gain_clusters.setdefault(t.scene_id, [0, 0])
            sc_pair[0] += (1 if oi.is_correct else 0) - (1 if ot.is_correct else 0)
            sc_pair[1] += 1

    n_shared = len(shared_ids)
    gain_pp = round(((img_corr - txt_corr) / n_shared) * 100.0, 2) if n_shared > 0 else None
    gain_ci = _bootstrap_cluster_interval(
        [(v[0], v[1]) for v in scene_gain_clusters.values()],
        seed=seed,
        unit="scene",
        scale=100.0,
    )
    return AblationMetrics(
        matched_task_count=n_shared,
        matched_valid_both=matched_valid,
        image_only_correct=img_only,
        question_only_correct=txt_only,
        both_correct=both_ok,
        neither_correct=neither_ok,
        image_accuracy=_ratio(img_corr, n_shared),
        question_only_accuracy=_ratio(txt_corr, n_shared),
        visual_grounding_gain_pp=gain_pp,
        gain_ci_pp=gain_ci,
        incomplete_or_failed_count=incomplete,
    )


def _group_accuracy_table(
    outcomes_by_mode: dict[EvaluationMode, dict[str, TaskOutcomeRecord]],
    tasks_by_id: dict[str, SelectedTaskEntry],
    key_fn,
) -> dict[str, dict[str, MetricRatio]]:
    grouped: dict[str, dict[str, list[int]]] = {}
    for mode, omap in outcomes_by_mode.items():
        for tid, o in omap.items():
            t = tasks_by_id.get(tid)
            if t is None:
                continue
            gkey = str(key_fn(t))
            pair = grouped.setdefault(gkey, {}).setdefault(mode.value, [0, 0])
            pair[1] += 1
            if o.is_correct:
                pair[0] += 1

    out: dict[str, dict[str, MetricRatio]] = {}
    for gkey in sorted(grouped.keys()):
        out[gkey] = {
            m: _ratio(nd[0], nd[1])
            for m, nd in sorted(grouped[gkey].items())
        }
    return out


def compute_experiment_analytics(
    *,
    experiment: ExperimentRecord,
    sampling_config: SamplingConfig,
    selected_tasks: list[SelectedTaskEntry],
    outcomes: list[TaskOutcomeRecord],
    pairs: list[CounterfactualPairRecord],
) -> ExperimentAnalyticsReport:
    """Compute comprehensive grouped analytics, ablations, counterfactuals, and CIs."""
    tasks_by_id = {t.task_id: t for t in selected_tasks}
    outcomes_by_mode: dict[EvaluationMode, dict[str, TaskOutcomeRecord]] = {}
    for o in outcomes:
        outcomes_by_mode.setdefault(o.evaluation_mode, {})[o.task_id] = o

    mode_summaries: dict[str, ModeMetricsSummary] = {}
    for mode in sorted(outcomes_by_mode.keys(), key=lambda m: m.value):
        mode_outcomes = list(outcomes_by_mode[mode].values())
        mode_summaries[mode.value] = _compute_mode_summary(
            mode,
            mode_outcomes,
            tasks_by_id,
            seed=experiment.sampling_seed,
        )

    ablation = _compute_ablation(
        outcomes_by_mode, tasks_by_id, seed=experiment.sampling_seed
    )

    counterfactual_summary: CounterfactualAnalyticsSummary | None = None
    if pairs and EvaluationMode.IMAGE in outcomes_by_mode:
        img_outcomes = outcomes_by_mode[EvaluationMode.IMAGE]
        preds: dict[str, ModelPredictionRecord] = {}
        for tid, o in img_outcomes.items():
            preds[tid] = ModelPredictionRecord(
                task_id=tid,
                predicted_answer=o.parsed_answer if o.is_valid_format else None,
                is_api_error=o.status
                in (
                    ResponseStatus.API_FAILURE,
                    ResponseStatus.TIMEOUT,
                    ResponseStatus.RATE_LIMIT,
                    ResponseStatus.UNSUPPORTED_CAPABILITY,
                    ResponseStatus.SKIPPED,
                ),
                is_parse_error=o.status == ResponseStatus.INVALID_FORMAT,
                latency_ms=o.latency_ms,
            )
        pair_metrics = compute_pair_evaluation_metrics(pairs, preds)
        pair_rows = derive_pair_outcome_rows(pairs, img_outcomes)
        incomplete_pairs = sum(1 for r in pair_rows if not r["pair_complete"])

        cat_a_rows = [
            r
            for r in pair_rows
            if r["pair_category"] == PairCategory.ANSWER_CHANGING_SEMANTIC.value
            and r["pair_complete"]
            and r["orig_correct"]
        ]
        persist_num = sum(1 for r in cat_a_rows if r["answer_changed"] is False)
        cat_b_rows = [
            r
            for r in pair_rows
            if r["pair_category"] == PairCategory.ANSWER_PRESERVING_SEMANTIC.value
            and r["twin_status"] != ResponseStatus.SKIPPED.value
        ]
        cat_b_num = sum(1 for r in cat_b_rows if r["twin_correct"])

        by_cat_nd: dict[str, list[int]] = {}
        by_op_nd: dict[str, list[int]] = {}
        pair_clusters: list[tuple[int, int]] = []
        for r in pair_rows:
            if not r["pair_complete"]:
                continue
            both_ok = 1 if (r["orig_correct"] and r["twin_correct"]) else 0
            pair_clusters.append((both_ok, 1))
            c_pair = by_cat_nd.setdefault(r["pair_category"], [0, 0])
            c_pair[1] += 1
            c_pair[0] += both_ok
            o_pair = by_op_nd.setdefault(r["intervention_operator"], [0, 0])
            o_pair[1] += 1
            o_pair[0] += both_ok

        counterfactual_summary = CounterfactualAnalyticsSummary(
            pair_metrics=pair_metrics,
            incomplete_pair_count=incomplete_pairs,
            incorrect_answer_persistence_rate=_ratio(persist_num, len(cat_a_rows)),
            answer_preserving_control_accuracy=_ratio(cat_b_num, len(cat_b_rows)),
            by_category={k: _ratio(v[0], v[1]) for k, v in sorted(by_cat_nd.items())},
            by_operator={k: _ratio(v[0], v[1]) for k, v in sorted(by_op_nd.items())},
            pair_joint_ci=_bootstrap_cluster_interval(
                pair_clusters, seed=experiment.sampling_seed, unit="pair"
            ),
        )

    rep_failures = extract_representative_failures(
        experiment_id=experiment.experiment_id,
        tasks_by_id=tasks_by_id,
        outcomes=outcomes,
        pairs=pairs,
    )
    failure_counts: dict[str, int] = {}
    for o in outcomes:
        if o.failure_category is not None:
            k = o.failure_category.value
            failure_counts[k] = failure_counts.get(k, 0) + 1

    def _depth_bucket(t: SelectedTaskEntry) -> str:
        if t.reasoning_depth <= 2:
            return "depth_1_2"
        if t.reasoning_depth <= 4:
            return "depth_3_4"
        return "depth_5_plus"

    notes = [
        (
            f"Execution kind: {experiment.execution_kind.value.upper()} "
            f"({experiment.provider.value} / {experiment.requested_model})."
        ),
        (
            f"Sampling strategy: {sampling_config.strategy.value} "
            f"(seed={sampling_config.seed}, selected_tasks={len(selected_tasks)})."
        ),
        (
            "Valid completed-response accuracy and end-to-end attempted-task accuracy are "
            "reported separately so API or formatting failures are never concealed."
        ),
    ]

    return ExperimentAnalyticsReport(
        experiment=experiment,
        sampling_config=sampling_config,
        mode_summaries=mode_summaries,
        ablation=ablation,
        counterfactual=counterfactual_summary,
        by_question_family=_group_accuracy_table(
            outcomes_by_mode, tasks_by_id, lambda t: t.question_family.value
        ),
        by_difficulty=_group_accuracy_table(
            outcomes_by_mode, tasks_by_id, lambda t: f"L{t.scene_difficulty}"
        ),
        by_topology=_group_accuracy_table(
            outcomes_by_mode, tasks_by_id, lambda t: t.topology_family
        ),
        by_answer_type=_group_accuracy_table(
            outcomes_by_mode, tasks_by_id, lambda t: t.answer_type.value
        ),
        by_complexity_depth=_group_accuracy_table(
            outcomes_by_mode, tasks_by_id, _depth_bucket
        ),
        failure_counts=dict(sorted(failure_counts.items())),
        representative_failures=rep_failures,
        notes=notes,
    )
