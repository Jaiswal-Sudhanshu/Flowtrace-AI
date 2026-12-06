"""Typed schemas for Phase 06 multimodal evaluation, budgeting, failures, and reports."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from flowtrace.schemas.counterfactual import InterventionOperator, PairCategory
from flowtrace.schemas.question import QuestionFamily
from flowtrace.schemas.task import AnswerType, ReferenceAnswerValue


class MetricRatio(BaseModel):
    """Exact numerator, denominator, and ratio (None when denominator is zero)."""

    model_config = ConfigDict(extra="forbid")

    numerator: int = Field(ge=0)
    denominator: int = Field(ge=0)
    value: float | None = None


class ModelPredictionRecord(BaseModel):
    """Normalized prediction output for a single evaluated task."""

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1)
    predicted_answer: Any = None
    is_api_error: bool = False
    is_parse_error: bool = False
    latency_ms: float | None = Field(default=None, ge=0.0)


class PairEvaluationMetrics(BaseModel):
    """Complete counterfactual and robustness evaluation metrics for a model run."""

    model_config = ConfigDict(extra="forbid")

    total_pairs: int = Field(ge=0)
    evaluated_predictions: int = Field(ge=0)
    missing_response_count: int = Field(ge=0)
    api_error_count: int = Field(ge=0)
    parse_error_count: int = Field(ge=0)
    baseline_accuracy: MetricRatio
    semantic_twin_accuracy: MetricRatio
    joint_pair_accuracy: MetricRatio
    conditional_counterfactual_accuracy: MetricRatio
    appearance_robustness: MetricRatio
    answer_preserving_consistency: MetricRatio
    semantic_answer_change_rate: MetricRatio
    semantic_correct_change_rate: MetricRatio


class ProviderName(StrEnum):
    """Supported model evaluation providers."""

    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    OPENAI = "openai"
    MOCK = "mock"


class ExecutionKind(StrEnum):
    """Explicit separation between live API evaluations and deterministic mock tests."""

    LIVE = "live"
    MOCK = "mock"


class EvaluationMode(StrEnum):
    """Single task evaluation modality."""

    IMAGE = "image"
    QUESTION_ONLY = "question_only"


class ModeSelection(StrEnum):
    """CLI/runner mode selector supporting single mode or matched ablation."""

    IMAGE = "image"
    QUESTION_ONLY = "question_only"
    BOTH = "both"


class ResponseStatus(StrEnum):
    """Deterministic outcome classification per (task, mode)."""

    CORRECT = "correct"
    INCORRECT = "incorrect"
    INVALID_FORMAT = "invalid_format"
    API_FAILURE = "api_failure"
    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    UNSUPPORTED_CAPABILITY = "unsupported_capability"
    SKIPPED = "skipped"


class FailureCategory(StrEnum):
    """Deterministic failure classification based on task metadata and outcome."""

    COMPONENT_COUNTING_ERROR = "component_counting_error"
    COMPONENT_STATE_RECOGNITION_ERROR = "component_state_recognition_error"
    DIRECT_CONNECTIVITY_ERROR = "direct_connectivity_error"
    PHYSICAL_REACHABILITY_ERROR = "physical_reachability_error"
    OPERATIONAL_REACHABILITY_ERROR = "operational_reachability_error"
    MULTI_HOP_PATH_ERROR = "multi_hop_path_error"
    ALTERNATIVE_ROUTE_ERROR = "alternative_route_error"
    CRITICAL_COMPONENT_ERROR = "critical_component_error"
    DIRECTED_CYCLE_DETECTION_ERROR = "directed_cycle_detection_error"
    UPSTREAM_DEPENDENCY_ERROR = "upstream_dependency_error"
    UNIQUE_SHORTEST_PATH_ERROR = "unique_shortest_path_error"
    COUNTERFACTUAL_ANSWER_PERSISTENCE = "counterfactual_answer_persistence"
    APPEARANCE_SENSITIVITY = "appearance_sensitivity"
    INVALID_RESPONSE_FORMAT = "invalid_response_format"
    EXECUTION_FAILURE = "execution_failure"


class SamplingStrategy(StrEnum):
    """Deterministic stratified sampling allocation strategies."""

    BALANCED = "balanced"
    PROPORTIONAL = "proportional"


class ExperimentStatus(StrEnum):
    """Lifecycle status of an evaluation experiment in SQLite."""

    PLANNED = "planned"
    RUNNING = "running"
    COMPLETED = "completed"
    BUDGET_EXHAUSTED = "budget_exhausted"
    FAILED = "failed"


class ModelPricing(BaseModel):
    """Per-1M-token USD pricing table entry (used only when explicitly configured)."""

    model_config = ConfigDict(extra="forbid")

    input_per_million_usd: float = Field(ge=0.0)
    output_per_million_usd: float = Field(ge=0.0)


class BudgetConfig(BaseModel):
    """Request, token, concurrency, retry, and monetary guards for live/mock evaluation."""

    model_config = ConfigDict(extra="forbid")

    max_requests: int = Field(default=50, ge=1)
    max_output_tokens: int = Field(default=256, ge=16, le=4096)
    max_concurrency: int = Field(default=2, ge=1, le=16)
    timeout_seconds: float = Field(default=45.0, gt=0.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    backoff_base_seconds: float = Field(default=1.0, ge=0.0)
    max_estimated_cost_usd: float | None = Field(default=None, ge=0.0)
    dry_run: bool = False


class SamplingConfig(BaseModel):
    """Deterministic experiment sampling configuration and selected IDs."""

    model_config = ConfigDict(extra="forbid")

    dataset_path: str = Field(min_length=1)
    dataset_kind: Literal["benchmark", "twins"]
    dataset_id: str = Field(min_length=1)
    dataset_checksum: str = Field(min_length=1)
    seed: int = Field(default=42, ge=0)
    count: int = Field(ge=1)
    strategy: SamplingStrategy = SamplingStrategy.BALANCED
    question_families: list[QuestionFamily] = Field(default_factory=list)
    difficulties: list[int] = Field(default_factory=list)
    topologies: list[str] = Field(default_factory=list)
    answer_types: list[AnswerType] = Field(default_factory=list)
    pair_categories: list[PairCategory] = Field(default_factory=list)
    intervention_operators: list[InterventionOperator] = Field(default_factory=list)
    selected_task_ids: list[str] = Field(default_factory=list)
    selected_pair_ids: list[str] = Field(default_factory=list)


class ProviderCapabilities(BaseModel):
    """Declared multimodal capabilities & host environment status for a provider."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    execution_kind: ExecutionKind
    supports_images: bool
    supports_system_prompt: bool
    supports_json_instruction: bool
    supports_temperature_zero: bool
    sdk_installed: bool
    credentials_configured: bool
    env_var_name: str | None = None


class ProviderCallRequest(BaseModel):
    """Strictly isolated model-facing payload passed to a provider adapter."""

    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(min_length=1)
    evaluation_mode: EvaluationMode
    answer_type: AnswerType
    system_prompt: str = Field(min_length=1)
    user_prompt: str = Field(min_length=1)
    image_bytes: bytes | None = None
    image_media_type: str = "image/png"
    max_output_tokens: int = Field(ge=16, le=4096)
    timeout_seconds: float = Field(gt=0.0)

    @model_validator(mode="after")
    def _validate_mode_image(self) -> ProviderCallRequest:
        if self.evaluation_mode == EvaluationMode.IMAGE and not self.image_bytes:
            raise ValueError("IMAGE mode requires non-empty image_bytes.")
        if self.evaluation_mode == EvaluationMode.QUESTION_ONLY and self.image_bytes is not None:
            raise ValueError("QUESTION_ONLY mode must never carry image_bytes.")
        return self


class ProviderCallResult(BaseModel):
    """Normalized provider response or classified API failure (zero secrets)."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    requested_model: str = Field(min_length=1)
    returned_model: str | None = None
    execution_kind: ExecutionKind
    success: bool
    raw_response: str | None = None
    error_category: ResponseStatus | None = None
    error_message: str | None = None
    retryable: bool = False
    latency_ms: float = Field(ge=0.0)
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    estimated_cost_usd: float | None = Field(default=None, ge=0.0)


class ParsedAnswerResult(BaseModel):
    """Strict deterministic response parsing outcome."""

    model_config = ConfigDict(extra="forbid")

    valid: bool
    parsed_answer: ReferenceAnswerValue | None = None
    error_reason: str | None = None


class SelectedTaskEntry(BaseModel):
    """Internal provenance record tying sampled task metadata to its reference answer."""

    model_config = ConfigDict(extra="forbid")

    presentation_index: int = Field(ge=0)
    task_id: str = Field(min_length=1)
    scene_id: str = Field(min_length=1)
    pair_id: str | None = None
    pair_role: Literal["single", "original", "twin"] = "single"
    question_family: QuestionFamily
    scene_difficulty: int = Field(ge=1, le=5)
    topology_family: str = Field(min_length=1)
    answer_type: AnswerType
    reasoning_depth: int = Field(ge=1)
    branch_count: int = Field(ge=0)
    pair_category: PairCategory | None = None
    intervention_operator: InterventionOperator | None = None
    image_path: str = Field(min_length=1)
    question: str = Field(min_length=1)
    reference_answer: ReferenceAnswerValue


class TaskOutcomeRecord(BaseModel):
    """Persisted evaluation outcome for one (task_id, evaluation_mode) item."""

    model_config = ConfigDict(extra="forbid")

    experiment_id: str
    task_id: str
    evaluation_mode: EvaluationMode
    execution_kind: ExecutionKind
    provider: ProviderName
    requested_model: str
    returned_model: str | None = None
    status: ResponseStatus
    is_correct: bool
    is_valid_format: bool
    raw_response: str | None = None
    parsed_answer: Any = None
    error_reason: str | None = None
    failure_category: FailureCategory | None = None
    latency_ms: float = Field(ge=0.0)
    input_tokens: int | None = None
    output_tokens: int | None = None
    retry_count: int = Field(default=0, ge=0)
    estimated_cost_usd: float | None = None
    timestamp_utc: str


class FailureCaseRecord(BaseModel):
    """Representative failure case artifact linking diagram, ground truth, and model output."""

    model_config = ConfigDict(extra="forbid")

    experiment_id: str
    task_id: str
    pair_id: str | None = None
    evaluation_mode: EvaluationMode
    image_path: str
    question: str
    reference_answer: ReferenceAnswerValue
    twin_reference_answer: ReferenceAnswerValue | None = None
    raw_response: str | None = None
    parsed_answer: Any = None
    twin_raw_response: str | None = None
    twin_parsed_answer: Any = None
    question_family: QuestionFamily
    scene_difficulty: int
    topology_family: str
    pair_category: PairCategory | None = None
    intervention_operator: InterventionOperator | None = None
    status: ResponseStatus
    failure_category: FailureCategory
    error_reason: str | None = None


class ExperimentRecord(BaseModel):
    """Top-level persisted SQLite experiment metadata record."""

    model_config = ConfigDict(extra="forbid")

    experiment_id: str
    execution_kind: ExecutionKind
    provider: ProviderName
    requested_model: str
    returned_model: str | None = None
    dataset_id: str
    dataset_kind: Literal["benchmark", "twins"]
    dataset_checksum: str
    modes: list[EvaluationMode]
    prompt_version: str
    prompt_hash: str
    sampling_seed: int
    status: ExperimentStatus
    created_at_utc: str
    updated_at_utc: str
    requests_attempted: int = Field(default=0, ge=0)
    requests_succeeded: int = Field(default=0, ge=0)
    requests_failed: int = Field(default=0, ge=0)
    retries_used: int = Field(default=0, ge=0)
    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    estimated_cost_usd: float | None = None


class DryRunPlan(BaseModel):
    """Budget & execution preview returned when --dry-run is specified."""

    model_config = ConfigDict(extra="forbid")

    provider: ProviderName
    requested_model: str
    execution_kind: ExecutionKind
    dataset_id: str
    dataset_kind: Literal["benchmark", "twins"]
    dataset_checksum: str
    sampling_strategy: SamplingStrategy
    sampling_seed: int
    selected_task_count: int
    selected_pair_count: int
    modes: list[EvaluationMode]
    planned_api_calls: int
    max_requests: int
    max_output_tokens: int
    budget_sufficient: bool
    estimated_cost_usd: float | None = None
    cost_status: str
    credentials_configured: bool
    sdk_installed: bool


class BootstrapInterval(BaseModel):
    """Clustered (scene- or pair-level) bootstrap 95% confidence interval."""

    model_config = ConfigDict(extra="forbid")

    estimate: float | None = None
    ci_lower: float | None = None
    ci_upper: float | None = None
    cluster_count: int = Field(ge=0)
    bootstrap_resamples: int = Field(ge=0)
    cluster_unit: Literal["scene", "pair"]


class ModeMetricsSummary(BaseModel):
    """Accuracy, completion, latency, and error breakdown for one evaluation mode."""

    model_config = ConfigDict(extra="forbid")

    mode: EvaluationMode
    total_attempted: int = Field(ge=0)
    valid_completed: int = Field(ge=0)
    correct_count: int = Field(ge=0)
    incorrect_count: int = Field(ge=0)
    invalid_format_count: int = Field(ge=0)
    api_failure_count: int = Field(ge=0)
    timeout_count: int = Field(ge=0)
    rate_limit_count: int = Field(ge=0)
    skipped_count: int = Field(ge=0)
    valid_accuracy: MetricRatio
    end_to_end_accuracy: MetricRatio
    completion_rate: MetricRatio
    invalid_response_rate: MetricRatio
    api_failure_rate: MetricRatio
    macro_family_accuracy: float | None = None
    mean_latency_ms: float | None = None
    median_latency_ms: float | None = None
    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    estimated_cost_usd: float | None = None
    accuracy_ci: BootstrapInterval | None = None


class AblationMetrics(BaseModel):
    """Matched comparison between image-enabled and question-only modes."""

    model_config = ConfigDict(extra="forbid")

    matched_task_count: int = Field(ge=0)
    matched_valid_both: int = Field(ge=0)
    image_only_correct: int = Field(ge=0)
    question_only_correct: int = Field(ge=0)
    both_correct: int = Field(ge=0)
    neither_correct: int = Field(ge=0)
    image_accuracy: MetricRatio
    question_only_accuracy: MetricRatio
    visual_grounding_gain_pp: float | None = None
    gain_ci_pp: BootstrapInterval | None = None
    incomplete_or_failed_count: int = Field(ge=0)


class CounterfactualAnalyticsSummary(BaseModel):
    """Extended counterfactual analytics complementing PairEvaluationMetrics."""

    model_config = ConfigDict(extra="forbid")

    pair_metrics: PairEvaluationMetrics
    incomplete_pair_count: int = Field(ge=0)
    incorrect_answer_persistence_rate: MetricRatio
    answer_preserving_control_accuracy: MetricRatio
    by_category: dict[str, MetricRatio] = Field(default_factory=dict)
    by_operator: dict[str, MetricRatio] = Field(default_factory=dict)
    pair_joint_ci: BootstrapInterval | None = None


class ExperimentAnalyticsReport(BaseModel):
    """Complete research analytics bundle for a single persisted experiment."""

    model_config = ConfigDict(extra="forbid")

    experiment: ExperimentRecord
    sampling_config: SamplingConfig
    mode_summaries: dict[str, ModeMetricsSummary] = Field(default_factory=dict)
    ablation: AblationMetrics | None = None
    counterfactual: CounterfactualAnalyticsSummary | None = None
    by_question_family: dict[str, dict[str, MetricRatio]] = Field(default_factory=dict)
    by_difficulty: dict[str, dict[str, MetricRatio]] = Field(default_factory=dict)
    by_topology: dict[str, dict[str, MetricRatio]] = Field(default_factory=dict)
    by_answer_type: dict[str, dict[str, MetricRatio]] = Field(default_factory=dict)
    by_complexity_depth: dict[str, dict[str, MetricRatio]] = Field(default_factory=dict)
    failure_counts: dict[str, int] = Field(default_factory=dict)
    representative_failures: list[FailureCaseRecord] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
