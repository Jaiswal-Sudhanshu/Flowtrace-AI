"""Deterministic Failure Fingerprint Engine and representative failure extraction."""

from __future__ import annotations

from typing import Any

from flowtrace.schemas.counterfactual import CounterfactualPairRecord, PairCategory
from flowtrace.schemas.evaluation import (
    EvaluationMode,
    FailureCaseRecord,
    FailureCategory,
    ResponseStatus,
    SelectedTaskEntry,
    TaskOutcomeRecord,
)
from flowtrace.schemas.question import QuestionFamily
from flowtrace.schemas.task import compare_answers

_FAMILY_FAILURE_MAP: dict[QuestionFamily, FailureCategory] = {
    QuestionFamily.COMPONENT_COUNTING: FailureCategory.COMPONENT_COUNTING_ERROR,
    QuestionFamily.STATE_RECOGNITION: FailureCategory.COMPONENT_STATE_RECOGNITION_ERROR,
    QuestionFamily.DIRECT_CONNECTIVITY: FailureCategory.DIRECT_CONNECTIVITY_ERROR,
    QuestionFamily.PHYSICAL_REACHABILITY: FailureCategory.PHYSICAL_REACHABILITY_ERROR,
    QuestionFamily.OPERATIONAL_REACHABILITY: FailureCategory.OPERATIONAL_REACHABILITY_ERROR,
    QuestionFamily.MULTI_HOP_PATH: FailureCategory.MULTI_HOP_PATH_ERROR,
    QuestionFamily.ALTERNATIVE_ROUTING: FailureCategory.ALTERNATIVE_ROUTE_ERROR,
    QuestionFamily.CRITICAL_COMPONENT: FailureCategory.CRITICAL_COMPONENT_ERROR,
    QuestionFamily.DIRECTED_CYCLE_DETECTION: FailureCategory.DIRECTED_CYCLE_DETECTION_ERROR,
    QuestionFamily.UPSTREAM_DEPENDENCY: FailureCategory.UPSTREAM_DEPENDENCY_ERROR,
    QuestionFamily.UNIQUE_SHORTEST_PATH: FailureCategory.UNIQUE_SHORTEST_PATH_ERROR,
}


def classify_single_task_failure(
    *,
    question_family: QuestionFamily,
    status: ResponseStatus,
) -> FailureCategory | None:
    """Classify an unsuccessful single-task outcome deterministically without CoT claims."""
    if status == ResponseStatus.CORRECT:
        return None
    if status == ResponseStatus.INVALID_FORMAT:
        return FailureCategory.INVALID_RESPONSE_FORMAT
    if status in (
        ResponseStatus.API_FAILURE,
        ResponseStatus.TIMEOUT,
        ResponseStatus.RATE_LIMIT,
        ResponseStatus.UNSUPPORTED_CAPABILITY,
        ResponseStatus.SKIPPED,
    ):
        return FailureCategory.EXECUTION_FAILURE
    return _FAMILY_FAILURE_MAP[question_family]


def derive_pair_outcome_rows(
    pairs: list[CounterfactualPairRecord],
    outcomes_by_task: dict[str, TaskOutcomeRecord],
) -> list[dict[str, Any]]:
    """Derive counterfactual pair-level outcomes and deterministic failure fingerprints."""
    rows: list[dict[str, Any]] = []
    for p in pairs:
        o_orig = outcomes_by_task.get(p.original_task_id)
        o_twin = outcomes_by_task.get(p.twin_task_id)
        orig_status = o_orig.status if o_orig else ResponseStatus.SKIPPED
        twin_status = o_twin.status if o_twin else ResponseStatus.SKIPPED
        orig_correct = bool(o_orig and o_orig.is_correct)
        twin_correct = bool(o_twin and o_twin.is_correct)
        pair_complete = bool(
            o_orig
            and o_twin
            and o_orig.is_valid_format
            and o_twin.is_valid_format
        )

        answer_changed: bool | None = None
        changed_correctly: bool | None = None
        if pair_complete:
            same = compare_answers(
                p.answer_type,
                o_orig.parsed_answer,  # type: ignore[union-attr]
                o_twin.parsed_answer,  # type: ignore[union-attr]
            )
            answer_changed = not same
            changed_correctly = answer_changed and twin_correct

        fail_cat: FailureCategory | None = None
        if o_orig is None or o_twin is None or not pair_complete:
            if (o_orig and o_orig.status == ResponseStatus.INVALID_FORMAT) or (
                o_twin and o_twin.status == ResponseStatus.INVALID_FORMAT
            ):
                fail_cat = FailureCategory.INVALID_RESPONSE_FORMAT
            elif not pair_complete:
                fail_cat = FailureCategory.EXECUTION_FAILURE
        elif p.pair_category == PairCategory.ANSWER_CHANGING_SEMANTIC:
            if orig_correct and not twin_correct:
                if answer_changed is False:
                    fail_cat = FailureCategory.COUNTERFACTUAL_ANSWER_PERSISTENCE
                else:
                    fail_cat = _FAMILY_FAILURE_MAP[p.question_family]
            elif not twin_correct:
                fail_cat = _FAMILY_FAILURE_MAP[p.question_family]
        elif p.pair_category == PairCategory.APPEARANCE_ONLY:
            if orig_correct and not twin_correct:
                fail_cat = FailureCategory.APPEARANCE_SENSITIVITY
            elif not twin_correct:
                fail_cat = _FAMILY_FAILURE_MAP[p.question_family]
        else:
            if not twin_correct:
                fail_cat = _FAMILY_FAILURE_MAP[p.question_family]

        rows.append(
            {
                "pair_id": p.pair_id,
                "pair_category": p.pair_category.value,
                "intervention_operator": p.intervention_operator.value,
                "original_task_id": p.original_task_id,
                "twin_task_id": p.twin_task_id,
                "orig_status": orig_status.value,
                "twin_status": twin_status.value,
                "orig_correct": orig_correct,
                "twin_correct": twin_correct,
                "answer_changed": answer_changed,
                "changed_correctly": changed_correctly,
                "pair_complete": pair_complete,
                "failure_category": fail_cat.value if fail_cat else None,
            }
        )
    return rows


def extract_representative_failures(
    *,
    experiment_id: str,
    tasks_by_id: dict[str, SelectedTaskEntry],
    outcomes: list[TaskOutcomeRecord],
    pairs: list[CounterfactualPairRecord],
    max_per_category: int = 3,
) -> list[FailureCaseRecord]:
    """Collect diverse, inspectable representative failures across categories."""
    per_cat: dict[FailureCategory, int] = {}
    records: list[FailureCaseRecord] = []

    outcomes_by_task_img = {
        o.task_id: o for o in outcomes if o.evaluation_mode == EvaluationMode.IMAGE
    }

    # Prioritize pair-level counterfactual and appearance-sensitivity failures first
    pair_rows = derive_pair_outcome_rows(pairs, outcomes_by_task_img) if pairs else []
    pair_map = {p.pair_id: p for p in pairs}
    for row in pair_rows:
        fc_val = row["failure_category"]
        if not fc_val:
            continue
        fc = FailureCategory(fc_val)
        if fc not in (
            FailureCategory.COUNTERFACTUAL_ANSWER_PERSISTENCE,
            FailureCategory.APPEARANCE_SENSITIVITY,
        ):
            continue
        if per_cat.get(fc, 0) >= max_per_category:
            continue
        p = pair_map[row["pair_id"]]
        o_twin = outcomes_by_task_img.get(p.twin_task_id)
        o_orig = outcomes_by_task_img.get(p.original_task_id)
        per_cat[fc] = per_cat.get(fc, 0) + 1
        records.append(
            FailureCaseRecord(
                experiment_id=experiment_id,
                task_id=p.twin_task_id,
                pair_id=p.pair_id,
                evaluation_mode=EvaluationMode.IMAGE,
                image_path=p.twin_image_path,
                question=p.question,
                reference_answer=p.original_reference_answer,
                twin_reference_answer=p.twin_reference_answer,
                raw_response=o_orig.raw_response if o_orig else None,
                parsed_answer=o_orig.parsed_answer if o_orig else None,
                twin_raw_response=o_twin.raw_response if o_twin else None,
                twin_parsed_answer=o_twin.parsed_answer if o_twin else None,
                question_family=p.question_family,
                scene_difficulty=p.scene_difficulty,
                topology_family=p.topology_family,
                pair_category=p.pair_category,
                intervention_operator=p.intervention_operator,
                status=o_twin.status if o_twin else ResponseStatus.SKIPPED,
                failure_category=fc,
                error_reason=o_twin.error_reason if o_twin else "missing_twin_response",
            )
        )

    for o in outcomes:
        if o.is_correct or o.failure_category is None:
            continue
        fc = o.failure_category
        if per_cat.get(fc, 0) >= max_per_category:
            continue
        task = tasks_by_id.get(o.task_id)
        if task is None:
            continue
        per_cat[fc] = per_cat.get(fc, 0) + 1
        records.append(
            FailureCaseRecord(
                experiment_id=experiment_id,
                task_id=task.task_id,
                pair_id=task.pair_id,
                evaluation_mode=o.evaluation_mode,
                image_path=task.image_path,
                question=task.question,
                reference_answer=task.reference_answer,
                raw_response=o.raw_response,
                parsed_answer=o.parsed_answer,
                question_family=task.question_family,
                scene_difficulty=task.scene_difficulty,
                topology_family=task.topology_family,
                pair_category=task.pair_category,
                intervention_operator=task.intervention_operator,
                status=o.status,
                failure_category=fc,
                error_reason=o.error_reason,
            )
        )
    return records
