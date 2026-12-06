"""Typed schemas for Phase 04 Counterfactual Twin Engine and dataset exports."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from flowtrace.schemas.question import QuestionFamily, QuestionSpec, SolverResult
from flowtrace.schemas.task import AnswerType, ReferenceAnswerValue, ValidationStatus


class PairCategory(StrEnum):
    """Experimental counterfactual twin categories."""

    ANSWER_CHANGING_SEMANTIC = "answer_changing_semantic"
    ANSWER_PRESERVING_SEMANTIC = "answer_preserving_semantic"
    APPEARANCE_ONLY = "appearance_only"


class InterventionOperator(StrEnum):
    """Supported semantic and appearance intervention operators."""

    VALVE_STATE = "valve_state"
    PUMP_STATE = "pump_state"
    BYPASS_AVAILABILITY = "bypass_availability"
    DIRECTION_REVERSAL = "direction_reversal"
    THEME_MONOCHROME = "theme_monochrome"
    THEME_BLUEPRINT = "theme_blueprint"
    STROKE_WEIGHT = "stroke_weight"
    FONT_SCALE = "font_scale"


class AnswerRelationship(StrEnum):
    """Expected or verified relationship between original and twin answers."""

    CHANGED = "changed"
    PRESERVED = "preserved"


class VisualDiffStats(BaseModel):
    """Pixel-level visual comparison statistics between original and twin images."""

    model_config = ConfigDict(extra="forbid")

    original_dimensions: tuple[int, int]
    twin_dimensions: tuple[int, int]
    dimensions_match: bool
    changed_pixel_count: int = Field(ge=0)
    total_pixel_count: int = Field(ge=1)
    changed_pixel_fraction: float = Field(ge=0.0, le=1.0)
    mean_abs_diff: float = Field(ge=0.0)
    diff_bbox: tuple[int, int, int, int] | None = None
    target_region_bbox: tuple[int, int, int, int] | None = None
    target_region_changed: bool
    unrelated_region_max_fraction: float = Field(ge=0.0, le=1.0)
    mask_path: str | None = None


class CounterfactualPairRecord(BaseModel):
    """Complete internal record for a validated counterfactual or appearance twin pair."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0", min_length=1)
    pair_id: str = Field(min_length=1)
    original_task_id: str = Field(min_length=1)
    twin_task_id: str = Field(min_length=1)
    original_scene_id: str = Field(min_length=1)
    twin_scene_id: str = Field(min_length=1)
    question_family: QuestionFamily
    question_spec: QuestionSpec
    question: str = Field(min_length=1)
    answer_type: AnswerType
    scene_difficulty: int = Field(ge=1, le=5)
    topology_family: str = Field(min_length=1)
    pair_category: PairCategory
    intervention_operator: InterventionOperator
    target_id: str | None = None
    original_value: Any
    modified_value: Any
    appearance_params: dict[str, Any] = Field(default_factory=dict)
    expected_answer_relationship: AnswerRelationship
    verified_answer_relationship: AnswerRelationship
    original_reference_answer: ReferenceAnswerValue
    twin_reference_answer: ReferenceAnswerValue
    original_image_path: str = Field(min_length=1)
    twin_image_path: str = Field(min_length=1)
    layout_invariance_verified: bool
    semantic_difference_count: int = Field(ge=0)
    visual_diff: VisualDiffStats
    primary_solver_original: SolverResult
    secondary_solver_original: SolverResult
    primary_solver_twin: SolverResult
    secondary_solver_twin: SolverResult
    generation_seed: int = Field(ge=0)
    validation_status: ValidationStatus = ValidationStatus.PENDING

    @model_validator(mode="after")
    def _validate_pair_consistency(self) -> CounterfactualPairRecord:
        if self.pair_category == PairCategory.ANSWER_CHANGING_SEMANTIC:
            if self.expected_answer_relationship != AnswerRelationship.CHANGED:
                raise ValueError("ANSWER_CHANGING_SEMANTIC pairs must expect CHANGED answer.")
        else:
            if self.expected_answer_relationship != AnswerRelationship.PRESERVED:
                raise ValueError(
                    "ANSWER_PRESERVING_SEMANTIC and APPEARANCE_ONLY pairs must expect "
                    "PRESERVED answer."
                )
        return self


class RejectedPairRecord(BaseModel):
    """Audit record for a candidate counterfactual pair rejected during validation."""

    model_config = ConfigDict(extra="forbid")

    pair_id: str
    original_task_id: str
    pair_category: PairCategory
    intervention_operator: InterventionOperator
    target_id: str | None = None
    rejection_reasons: list[str]


class TwinGenerationReport(BaseModel):
    """Aggregate statistics emitted by `generate-twins`."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    master_seed: int = Field(ge=0)
    requested_count: int = Field(ge=1)
    total_candidates: int = Field(ge=0)
    accepted_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)
    solver_disagreement_count: int = Field(ge=0)
    unique_source_scenes: int = Field(ge=0)
    generation_duration_seconds: float = Field(ge=0.0)
    validation_duration_seconds: float = Field(ge=0.0)
    category_distribution: dict[str, int] = Field(default_factory=dict)
    operator_distribution: dict[str, int] = Field(default_factory=dict)
    question_family_distribution: dict[str, int] = Field(default_factory=dict)
    difficulty_distribution: dict[str, int] = Field(default_factory=dict)
    topology_distribution: dict[str, int] = Field(default_factory=dict)
    answer_type_distribution: dict[str, int] = Field(default_factory=dict)
    answer_relationship_distribution: dict[str, int] = Field(default_factory=dict)
    rejection_reasons: dict[str, int] = Field(default_factory=dict)


class TwinValidationReport(BaseModel):
    """Aggregate report emitted by `validate-twins`."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    passed: bool
    total_pairs: int = Field(ge=0)
    valid_pairs: int = Field(ge=0)
    invalid_pairs: int = Field(ge=0)
    solver_disagreement_count: int = Field(ge=0)
    validation_duration_seconds: float = Field(ge=0.0)
    failure_reasons: dict[str, int] = Field(default_factory=dict)
    invalid_pair_ids: list[str] = Field(default_factory=list)


class TwinDatasetManifest(BaseModel):
    """Portable manifest for a Phase 04 counterfactual twin dataset."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0", min_length=1)
    dataset_id: str = Field(min_length=1)
    source_tasks_dataset_id: str = Field(min_length=1)
    master_seed: int = Field(ge=0)
    generation_config: dict[str, Any] = Field(default_factory=dict)
    relative_paths: dict[str, str] = Field(default_factory=dict)
    checksums: dict[str, str] = Field(default_factory=dict)
    scene_map: dict[str, dict[str, str]] = Field(default_factory=dict)
