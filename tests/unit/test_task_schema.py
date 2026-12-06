"""Unit tests for benchmark task schemas, isolation, and answer comparison."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from flowtrace.schemas.task import (
    AnswerType,
    BenchmarkTask,
    Difficulty,
    InterventionCategory,
    InterventionMetadata,
    ModelFacingTask,
    TaskFamily,
    ValidationStatus,
    compare_answers,
)


def _sample_task(**overrides: object) -> BenchmarkTask:
    base: dict[str, object] = {
        "task_id": "task-001",
        "seed": 42,
        "scene_id": "scene-001",
        "task_family": TaskFamily.VALVE_ISOLATION,
        "difficulty": Difficulty.MEDIUM,
        "image_path": "datasets/demo/scene-001.png",
        "question": "Can fluid reach Tank B from Tank A?",
        "answer_type": AnswerType.BOOLEAN,
        "reference_answer": True,
        "reasoning_depth": 3,
        "validation_status": ValidationStatus.VALID,
        "generation_metadata": {"solver_agreement": True},
        "response_format_instructions": "Answer with true or false.",
    }
    base.update(overrides)
    return BenchmarkTask.model_validate(base)


def test_benchmark_task_validation_and_set_normalization() -> None:
    task = _sample_task(
        task_family=TaskFamily.COMPONENT_IDENTIFICATION,
        answer_type=AnswerType.COMPONENT_SET,
        reference_answer=["valve_2", "valve_1"],
    )
    assert task.reference_answer == ["valve_1", "valve_2"]


def test_benchmark_task_rejects_mismatched_answer_types() -> None:
    # In Python isinstance(True, int) is True — ensure INTEGER rejects booleans.
    with pytest.raises(ValidationError, match="INTEGER requires an int"):
        _sample_task(answer_type=AnswerType.INTEGER, reference_answer=True)

    with pytest.raises(ValidationError, match="BOOLEAN requires a bool"):
        _sample_task(answer_type=AnswerType.BOOLEAN, reference_answer=1)

    with pytest.raises(ValidationError, match="duplicate component IDs"):
        _sample_task(
            answer_type=AnswerType.COMPONENT_SET,
            reference_answer=["v1", "v1"],
        )

    with pytest.raises(ValidationError, match="non-empty list"):
        _sample_task(answer_type=AnswerType.COMPONENT_PATH, reference_answer=[])


def test_intervention_requires_pair_id() -> None:
    intervention = InterventionMetadata(
        category=InterventionCategory.SEMANTIC,
        target_component_id="valve_1",
        attribute="state",
        original_value="open",
        new_value="closed",
        expected_answer_changed=True,
    )
    with pytest.raises(ValidationError, match="must define a pair_id"):
        _sample_task(intervention=intervention, pair_id=None)

    paired = _sample_task(
        task_family=TaskFamily.COUNTERFACTUAL_REASONING,
        intervention=intervention,
        pair_id="pair-001",
    )
    assert paired.pair_id == "pair-001"


def test_model_facing_representation_excludes_ground_truth() -> None:
    task = _sample_task(
        pair_id="pair-001",
        intervention=InterventionMetadata(
            category=InterventionCategory.SEMANTIC,
            target_component_id="valve_1",
            attribute="state",
            original_value="open",
            new_value="closed",
            expected_answer_changed=True,
        ),
    )
    model_view = task.to_model_facing()
    dumped = model_view.model_dump()

    assert set(dumped.keys()) == {
        "task_id",
        "image_path",
        "question",
        "answer_type",
        "response_format_instructions",
    }
    assert "reference_answer" not in dumped
    assert "scene_id" not in dumped
    assert "seed" not in dumped
    assert "intervention" not in dumped
    assert "generation_metadata" not in dumped

    with pytest.raises(ValidationError):
        ModelFacingTask.model_validate({**dumped, "reference_answer": True})


def test_compare_answers_type_aware() -> None:
    assert compare_answers(AnswerType.BOOLEAN, True, True) is True
    assert compare_answers(AnswerType.BOOLEAN, 1, True) is False

    assert compare_answers(AnswerType.INTEGER, 3, 3) is True
    assert compare_answers(AnswerType.INTEGER, True, 1) is False

    assert compare_answers(AnswerType.COMPONENT_ID, " pump_1 ", "pump_1") is True
    assert compare_answers(AnswerType.COMPONENT_ID, "pump_2", "pump_1") is False

    assert compare_answers(AnswerType.COMPONENT_SET, ["b", "a"], ["a", "b"]) is True
    assert compare_answers(AnswerType.COMPONENT_SET, ["a"], ["a", "b"]) is False

    assert compare_answers(AnswerType.COMPONENT_PATH, ["a", "b"], ["a", "b"]) is True
    assert compare_answers(AnswerType.COMPONENT_PATH, ["b", "a"], ["a", "b"]) is False
