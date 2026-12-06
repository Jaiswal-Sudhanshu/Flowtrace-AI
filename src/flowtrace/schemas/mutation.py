"""Typed schemas for Phase 05 Mutation Validation Laboratory."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class MutationCategory(StrEnum):
    """Categories of deliberate faults injected in the mutation laboratory."""

    GROUND_TRUTH = "ground_truth"
    GRAPH = "graph"
    RENDERING = "rendering"
    TWIN_INTEGRITY = "twin_integrity"
    SOLVER = "solver"
    CONTROL = "control"


class MutationOutcome(StrEnum):
    """Classification of a single mutation experiment."""

    KILLED = "killed"
    SURVIVED = "survived"
    EQUIVALENT = "equivalent"
    EXECUTION_ERROR = "execution_error"


class MutationCaseResult(BaseModel):
    """Result of executing a single mutation operator or unmodified control."""

    model_config = ConfigDict(extra="forbid")

    mutation_id: str = Field(min_length=1)
    category: MutationCategory
    operator_name: str = Field(min_length=1)
    artifact_id: str = Field(min_length=1)
    expected_outcome: str = Field(min_length=1)
    actual_outcome: str = Field(min_length=1)
    classification: MutationOutcome
    detecting_validator: str = ""
    failure_reason: str = ""
    duration_ms: float = Field(ge=0.0)


class MutationReport(BaseModel):
    """Aggregate mutation laboratory score and control false-rejection summary."""

    model_config = ConfigDict(extra="forbid")

    dataset_id: str = Field(min_length=1)
    total_experiments: int = Field(ge=0)
    applicable_mutations: int = Field(ge=0)
    killed: int = Field(ge=0)
    survived: int = Field(ge=0)
    equivalent: int = Field(ge=0)
    execution_errors: int = Field(ge=0)
    mutation_score: float = Field(ge=0.0, le=1.0)
    control_count: int = Field(ge=0)
    control_false_rejections: int = Field(ge=0)
    control_false_rejection_rate: float = Field(ge=0.0, le=1.0)
    duration_seconds: float = Field(ge=0.0)
    category_breakdown: dict[str, dict[str, int]] = Field(default_factory=dict)
    surviving_mutation_ids: list[str] = Field(default_factory=list)
    cases: list[MutationCaseResult] = Field(default_factory=list)
