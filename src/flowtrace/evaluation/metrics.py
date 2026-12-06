"""Pure evaluation metric computations for counterfactual and baseline model evaluation."""

from __future__ import annotations

from flowtrace.schemas.counterfactual import CounterfactualPairRecord, PairCategory
from flowtrace.schemas.evaluation import (
    MetricRatio,
    ModelPredictionRecord,
    PairEvaluationMetrics,
)
from flowtrace.schemas.task import compare_answers


def _ratio(num: int, den: int) -> MetricRatio:
    return MetricRatio(
        numerator=num,
        denominator=den,
        value=round(num / den, 4) if den > 0 else None,
    )


def _is_valid_prediction(pred: ModelPredictionRecord | None) -> bool:
    return (
        pred is not None
        and not pred.is_api_error
        and not pred.is_parse_error
        and pred.predicted_answer is not None
    )


def compute_pair_evaluation_metrics(
    pairs: list[CounterfactualPairRecord],
    predictions: dict[str, ModelPredictionRecord],
) -> PairEvaluationMetrics:
    """Compute baseline, counterfactual, robustness, and consistency metrics without API calls."""
    seen_task_ids: set[str] = set()
    missing_count = 0
    api_errors = 0
    parse_errors = 0
    evaluated_preds = 0

    for p in pairs:
        for tid in (p.original_task_id, p.twin_task_id):
            if tid in seen_task_ids:
                continue
            seen_task_ids.add(tid)
            pred = predictions.get(tid)
            if pred is None:
                missing_count += 1
            else:
                evaluated_preds += 1
                if pred.is_api_error:
                    api_errors += 1
                if pred.is_parse_error:
                    parse_errors += 1

    # Deduplicate baseline accuracy across unique original tasks evaluated
    orig_task_seen: set[str] = set()
    base_num = 0
    base_den = 0

    sem_num = 0
    sem_den = 0

    joint_num = 0
    joint_den = 0

    cond_cf_num = 0
    cond_cf_den = 0

    app_rob_num = 0
    app_rob_den = 0

    pres_cons_num = 0
    pres_cons_den = 0

    sem_changed_num = 0
    sem_correct_changed_num = 0
    sem_chg_den = 0

    for p in pairs:
        orig_pred = predictions.get(p.original_task_id)
        twin_pred = predictions.get(p.twin_task_id)

        orig_valid = _is_valid_prediction(orig_pred)
        twin_valid = _is_valid_prediction(twin_pred)

        orig_correct = (
            orig_valid
            and compare_answers(
                p.answer_type,
                orig_pred.predicted_answer,  # type: ignore[union-attr]
                p.original_reference_answer,
            )
        )
        twin_correct = (
            twin_valid
            and compare_answers(
                p.answer_type,
                twin_pred.predicted_answer,  # type: ignore[union-attr]
                p.twin_reference_answer,
            )
        )

        if p.original_task_id not in orig_task_seen and orig_pred is not None:
            orig_task_seen.add(p.original_task_id)
            base_den += 1
            if orig_correct:
                base_num += 1

        if orig_pred is not None and twin_pred is not None:
            joint_den += 1
            if orig_correct and twin_correct:
                joint_num += 1

        if p.pair_category in (
            PairCategory.ANSWER_CHANGING_SEMANTIC,
            PairCategory.ANSWER_PRESERVING_SEMANTIC,
        ):
            if twin_pred is not None:
                sem_den += 1
                if twin_correct:
                    sem_num += 1

        if p.pair_category == PairCategory.ANSWER_CHANGING_SEMANTIC:
            if orig_pred is not None and twin_pred is not None:
                sem_chg_den += 1
                if orig_valid and twin_valid:
                    same_pred = compare_answers(
                        p.answer_type,
                        orig_pred.predicted_answer,  # type: ignore[union-attr]
                        twin_pred.predicted_answer,  # type: ignore[union-attr]
                    )
                    if not same_pred:
                        sem_changed_num += 1
                        if twin_correct:
                            sem_correct_changed_num += 1
                if orig_correct:
                    cond_cf_den += 1
                    if twin_correct:
                        cond_cf_num += 1

        if p.pair_category == PairCategory.APPEARANCE_ONLY:
            if orig_pred is not None and twin_pred is not None and orig_correct:
                app_rob_den += 1
                if twin_correct:
                    app_rob_num += 1

        if p.pair_category in (
            PairCategory.ANSWER_PRESERVING_SEMANTIC,
            PairCategory.APPEARANCE_ONLY,
        ):
            if orig_pred is not None and twin_pred is not None:
                pres_cons_den += 1
                if orig_valid and twin_valid and compare_answers(
                    p.answer_type,
                    orig_pred.predicted_answer,  # type: ignore[union-attr]
                    twin_pred.predicted_answer,  # type: ignore[union-attr]
                ):
                    pres_cons_num += 1

    return PairEvaluationMetrics(
        total_pairs=len(pairs),
        evaluated_predictions=evaluated_preds,
        missing_response_count=missing_count,
        api_error_count=api_errors,
        parse_error_count=parse_errors,
        baseline_accuracy=_ratio(base_num, base_den),
        semantic_twin_accuracy=_ratio(sem_num, sem_den),
        joint_pair_accuracy=_ratio(joint_num, joint_den),
        conditional_counterfactual_accuracy=_ratio(cond_cf_num, cond_cf_den),
        appearance_robustness=_ratio(app_rob_num, app_rob_den),
        answer_preserving_consistency=_ratio(pres_cons_num, pres_cons_den),
        semantic_answer_change_rate=_ratio(sem_changed_num, sem_chg_den),
        semantic_correct_change_rate=_ratio(sem_correct_changed_num, sem_chg_den),
    )
