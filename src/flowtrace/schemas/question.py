"""Structured question specifications, solver results, and benchmark dataset schemas."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from flowtrace.schemas.task import (
    AnswerType,
    ModelFacingTask,
    ReferenceAnswerValue,
    ValidationStatus,
    _validate_answer_value,
)


class QuestionFamily(StrEnum):
    """Supported visual reasoning question families."""

    COMPONENT_COUNTING = "component_counting"
    STATE_RECOGNITION = "state_recognition"
    DIRECT_CONNECTIVITY = "direct_connectivity"
    PHYSICAL_REACHABILITY = "physical_reachability"
    OPERATIONAL_REACHABILITY = "operational_reachability"
    MULTI_HOP_PATH = "multi_hop_path"
    ALTERNATIVE_ROUTING = "alternative_routing"
    CRITICAL_COMPONENT = "critical_component"
    DIRECTED_CYCLE_DETECTION = "directed_cycle_detection"
    UPSTREAM_DEPENDENCY = "upstream_dependency"
    UNIQUE_SHORTEST_PATH = "unique_shortest_path"


class GraphMode(StrEnum):
    """Graph evaluation mode for a question specification."""

    SCENE = "scene"
    PHYSICAL = "physical"
    OPERATIONAL = "operational"


class QuestionSpec(BaseModel):
    """Structured machine-readable specification of a reasoning question."""

    model_config = ConfigDict(extra="forbid")

    question_family: QuestionFamily
    graph_mode: GraphMode
    answer_type: AnswerType
    source_id: str | None = None
    target_id: str | None = None
    relevant_component_ids: list[str] = Field(default_factory=list)
    parameters: dict[str, Any] = Field(default_factory=dict)
    template_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def _normalize_relevant_ids(self) -> QuestionSpec:
        seen: set[str] = set()
        unique: list[str] = []
        for cid in self.relevant_component_ids:
            if cid not in seen:
                seen.add(cid)
                unique.append(cid)
        self.relevant_component_ids = sorted(unique)
        return self


class SolverResult(BaseModel):
    """Output returned by an independent deterministic solver."""

    model_config = ConfigDict(extra="forbid")

    solver_name: str = Field(min_length=1)
    success: bool
    answer: ReferenceAnswerValue | None = None
    error: str | None = None
    explanation: str = ""
    details: dict[str, Any] = Field(default_factory=dict)


class TaskComplexityMetadata(BaseModel):
    """Reproducible structural complexity proxies for a generated task."""

    model_config = ConfigDict(extra="forbid")

    reasoning_depth: int = Field(ge=1)
    min_relevant_path_length: int | None = Field(default=None, ge=0)
    branch_count: int = Field(ge=0)
    relevant_state_dependent_components: int = Field(ge=0)
    alternative_path_count: int | None = Field(default=None, ge=0)
    relevant_component_count: int = Field(ge=0)
    distractor_component_count: int = Field(ge=0)
    has_directed_cycle: bool


class BenchmarkTaskRecord(BaseModel):
    """Full internal Phase 03 benchmark task record with dual-solver verification."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0", min_length=1)
    task_id: str = Field(min_length=1)
    scene_id: str = Field(min_length=1)
    seed: int = Field(ge=0)
    question_family: QuestionFamily
    question_spec: QuestionSpec
    question: str = Field(min_length=1)
    image_path: str = Field(min_length=1)
    answer_type: AnswerType
    reference_answer: ReferenceAnswerValue
    scene_difficulty: int = Field(ge=1, le=5)
    topology_family: str = Field(min_length=1)
    theme: str = Field(min_length=1)
    complexity: TaskComplexityMetadata
    semantic_fingerprint: str = Field(min_length=1)
    primary_solver_result: SolverResult
    secondary_solver_result: SolverResult
    validation_status: ValidationStatus = ValidationStatus.PENDING
    response_format_instructions: str = Field(min_length=1)
    generation_metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_answer_alignment(self) -> BenchmarkTaskRecord:
        self.reference_answer = _validate_answer_value(
            self.answer_type, self.reference_answer
        )
        if self.question_spec.answer_type != self.answer_type:
            raise ValueError(
                "BenchmarkTaskRecord.answer_type must match question_spec.answer_type."
            )
        return self

    def to_model_facing(self) -> ModelFacingTask:
        """Project to leakage-free ModelFacingTask without scene_id or reference_answer."""
        return ModelFacingTask(
            task_id=self.task_id,
            image_path=self.image_path,
            question=self.question,
            answer_type=self.answer_type,
            response_format_instructions=self.response_format_instructions,
        )


class RejectedTaskRecord(BaseModel):
    """Audit record for a candidate task rejected during generation or validation."""

    model_config = ConfigDict(extra="forbid")

    task_id: str
    scene_id: str
    question_family: QuestionFamily
    question_spec: QuestionSpec
    rejection_reasons: list[str]
    primary_answer: Any = None
    secondary_answer: Any = None


class TaskValidationReport(BaseModel):
    """Aggregate report emitted by `validate-tasks` and task export."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    passed: bool
    total_tasks: int = Field(ge=0)
    valid_tasks: int = Field(ge=0)
    invalid_tasks: int = Field(ge=0)
    solver_disagreement_count: int = Field(ge=0)
    validation_duration_seconds: float = Field(ge=0.0)
    failure_reasons: dict[str, int] = Field(default_factory=dict)
    invalid_task_ids: list[str] = Field(default_factory=list)


class CandidateAccounting(BaseModel):
    """Explicit candidate funnel and solver agreement accounting for benchmark tasks."""

    model_config = ConfigDict(extra="forbid")

    enumerated_candidates: int = Field(ge=0)
    ineligible_candidates: int = Field(ge=0)
    duplicate_candidates: int = Field(ge=0)
    attempted_validation: int = Field(ge=0)
    validation_failures: int = Field(ge=0)
    eligible_unselected_candidates: int = Field(ge=0)
    accepted_tasks: int = Field(ge=0)
    pre_selection_solver_agreed: int = Field(ge=0)
    pre_selection_solver_total: int = Field(ge=0)
    exported_solver_agreed: int = Field(ge=0)
    exported_solver_total: int = Field(ge=0)


class TaskGenerationReport(BaseModel):
    """Generation metrics emitted by `generate-tasks`."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str
    master_seed: int = Field(ge=0)
    requested_count: int = Field(ge=1)
    total_candidates: int = Field(ge=0)
    accepted_count: int = Field(ge=0)
    rejected_count: int = Field(ge=0)
    semantic_duplicate_count: int = Field(ge=0)
    solver_disagreement_count: int = Field(ge=0)
    solver_agreement_rate_pre_rejection: float = Field(ge=0.0, le=1.0)
    unique_scenes: int = Field(ge=0)
    generation_duration_seconds: float = Field(ge=0.0)
    validation_duration_seconds: float = Field(ge=0.0)
    question_family_distribution: dict[str, int] = Field(default_factory=dict)
    difficulty_distribution: dict[str, int] = Field(default_factory=dict)
    topology_distribution: dict[str, int] = Field(default_factory=dict)
    answer_distribution_summary: dict[str, dict[str, int]] = Field(default_factory=dict)
    rejection_reasons: dict[str, int] = Field(default_factory=dict)
    candidate_accounting: CandidateAccounting | None = None


class TaskDatasetManifest(BaseModel):
    """Portable manifest for a Phase 03 benchmark task dataset."""

    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="1.0.0", min_length=1)
    dataset_id: str = Field(min_length=1)
    source_scenes_dataset_id: str = Field(min_length=1)
    master_seed: int = Field(ge=0)
    generation_config: dict[str, Any] = Field(default_factory=dict)
    relative_paths: dict[str, str] = Field(default_factory=dict)
    checksums: dict[str, str] = Field(default_factory=dict)
    scene_map: dict[str, dict[str, str]] = Field(default_factory=dict)
