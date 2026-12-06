"""Benchmark task schemas, model-facing views, and deterministic answer comparison."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class TaskFamily(StrEnum):
    """Visual reasoning task families supported by FlowTrace AI."""

    COMPONENT_IDENTIFICATION = "component_identification"
    DIRECT_CONNECTION = "direct_connection"
    DIRECTED_REACHABILITY = "directed_reachability"
    VALVE_ISOLATION = "valve_isolation"
    ALTERNATIVE_ROUTE = "alternative_route"
    COUNTERFACTUAL_REASONING = "counterfactual_reasoning"
    VISUAL_ROBUSTNESS = "visual_robustness"


class Difficulty(StrEnum):
    """Task reasoning difficulty levels."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"


class AnswerType(StrEnum):
    """Typed answer formats for deterministic evaluation."""

    BOOLEAN = "boolean"
    INTEGER = "integer"
    CATEGORICAL = "categorical"
    HOP_COUNT = "hop_count"
    COMPONENT_ID = "component_id"
    COMPONENT_SET = "component_set"
    COMPONENT_PATH = "component_path"


UNREACHABLE_SENTINEL = "UNREACHABLE"


class ValidationStatus(StrEnum):
    """Lifecycle validation status for generated benchmark tasks."""

    PENDING = "pending"
    VALID = "valid"
    INVALID = "invalid"


class InterventionCategory(StrEnum):
    """Counterfactual twin intervention categories."""

    SEMANTIC = "semantic"
    APPEARANCE = "appearance"


class InterventionMetadata(BaseModel):
    """Metadata describing a paired counterfactual or visual robustness edit."""

    model_config = ConfigDict(extra="forbid")

    category: InterventionCategory
    target_component_id: str | None = None
    attribute: str = Field(min_length=1)
    original_value: Any
    new_value: Any
    expected_answer_changed: bool
    description: str = ""


ReferenceAnswerValue = bool | int | str | list[str]


def _validate_answer_value(answer_type: AnswerType, value: Any) -> ReferenceAnswerValue:
    """Validate that a reference answer matches its declared AnswerType."""
    if answer_type == AnswerType.BOOLEAN:
        if not isinstance(value, bool):
            raise ValueError(
                f"AnswerType.BOOLEAN requires a bool reference_answer, got {type(value).__name__}."
            )
        return value

    if answer_type == AnswerType.INTEGER:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(
                f"AnswerType.INTEGER requires an int reference_answer, got {type(value).__name__}."
            )
        return value

    if answer_type == AnswerType.CATEGORICAL:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "AnswerType.CATEGORICAL requires a non-empty string reference_answer."
            )
        return value.strip().lower()

    if answer_type == AnswerType.HOP_COUNT:
        if isinstance(value, str) and value.strip().upper() == UNREACHABLE_SENTINEL:
            return UNREACHABLE_SENTINEL
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(
                "AnswerType.HOP_COUNT requires a non-negative int or 'UNREACHABLE'."
            )
        return value

    if answer_type == AnswerType.COMPONENT_ID:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(
                "AnswerType.COMPONENT_ID requires a non-empty string reference_answer."
            )
        return value

    if answer_type == AnswerType.COMPONENT_SET:
        if not isinstance(value, list) or not all(
            isinstance(item, str) and bool(item.strip()) for item in value
        ):
            raise ValueError(
                "AnswerType.COMPONENT_SET requires a list of non-empty strings."
            )
        if len(set(value)) != len(value):
            raise ValueError(
                "AnswerType.COMPONENT_SET must not contain duplicate component IDs."
            )
        return sorted(value)

    if answer_type == AnswerType.COMPONENT_PATH:
        if (
            not isinstance(value, list)
            or not value
            or not all(isinstance(item, str) and bool(item.strip()) for item in value)
        ):
            raise ValueError(
                "AnswerType.COMPONENT_PATH requires a non-empty list of component IDs."
            )
        return value

    raise ValueError(f"Unsupported answer_type: {answer_type!r}.")


class ModelFacingTask(BaseModel):
    """Sanitized task payload exposed to evaluated multimodal models.

    Strictly excludes reference answers, internal scene graphs, seeds,
    solver outputs, and intervention metadata.
    """

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1)
    image_path: str = Field(min_length=1)
    question: str = Field(min_length=1)
    answer_type: AnswerType
    response_format_instructions: str = Field(default="")


class BenchmarkTask(BaseModel):
    """Full internal benchmark task record with provenance and ground truth."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0", min_length=1)
    task_id: str = Field(min_length=1)
    seed: int = Field(ge=0)
    scene_id: str = Field(min_length=1)
    task_family: TaskFamily
    difficulty: Difficulty
    image_path: str = Field(min_length=1)
    question: str = Field(min_length=1)
    answer_type: AnswerType
    reference_answer: ReferenceAnswerValue
    reasoning_depth: int = Field(ge=1)
    pair_id: str | None = None
    intervention: InterventionMetadata | None = None
    validation_status: ValidationStatus = ValidationStatus.PENDING
    generation_metadata: dict[str, Any] = Field(default_factory=dict)
    response_format_instructions: str = ""

    @model_validator(mode="after")
    def _validate_task_consistency(self) -> BenchmarkTask:
        self.reference_answer = _validate_answer_value(
            self.answer_type, self.reference_answer
        )
        if self.intervention is not None and not self.pair_id:
            raise ValueError("Tasks with intervention metadata must define a pair_id.")
        return self

    def to_model_facing(self) -> ModelFacingTask:
        """Create a sanitized ModelFacingTask without ground-truth or graph leakage."""
        return ModelFacingTask(
            task_id=self.task_id,
            image_path=self.image_path,
            question=self.question,
            answer_type=self.answer_type,
            response_format_instructions=self.response_format_instructions,
        )


def compare_answers(answer_type: AnswerType, predicted: Any, reference: Any) -> bool:
    """Deterministically compare a predicted answer against a typed reference answer."""
    normalized_ref = _validate_answer_value(answer_type, reference)

    if answer_type == AnswerType.BOOLEAN:
        return isinstance(predicted, bool) and predicted == normalized_ref

    if answer_type == AnswerType.INTEGER:
        return (
            isinstance(predicted, int)
            and not isinstance(predicted, bool)
            and predicted == normalized_ref
        )

    if answer_type == AnswerType.CATEGORICAL:
        return (
            isinstance(predicted, str)
            and predicted.strip().lower() == normalized_ref
        )

    if answer_type == AnswerType.HOP_COUNT:
        if normalized_ref == UNREACHABLE_SENTINEL:
            return (
                isinstance(predicted, str)
                and predicted.strip().upper() == UNREACHABLE_SENTINEL
            )
        return (
            isinstance(predicted, int)
            and not isinstance(predicted, bool)
            and predicted == normalized_ref
        )

    if answer_type == AnswerType.COMPONENT_ID:
        return isinstance(predicted, str) and predicted.strip() == normalized_ref

    if answer_type == AnswerType.COMPONENT_SET:
        if not isinstance(predicted, (list, set, tuple)):
            return False
        if not all(isinstance(item, str) and bool(item.strip()) for item in predicted):
            return False
        return {item.strip() for item in predicted} == set(normalized_ref)

    if answer_type == AnswerType.COMPONENT_PATH:
        if not isinstance(predicted, (list, tuple)):
            return False
        if not all(isinstance(item, str) and bool(item.strip()) for item in predicted):
            return False
        return [item.strip() for item in predicted] == list(normalized_ref)

    raise ValueError(f"Unsupported answer_type: {answer_type!r}.")
