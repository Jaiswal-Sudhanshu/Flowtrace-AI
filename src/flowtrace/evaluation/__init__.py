"""Evaluation, counterfactual metrics, providers, persistence, and analytics package."""

from flowtrace.evaluation.analytics import compute_experiment_analytics
from flowtrace.evaluation.failures import (
    classify_single_task_failure,
    derive_pair_outcome_rows,
    extract_representative_failures,
)
from flowtrace.evaluation.metrics import (
    MetricRatio,
    ModelPredictionRecord,
    PairEvaluationMetrics,
    compute_pair_evaluation_metrics,
)
from flowtrace.evaluation.parser import parse_model_response, score_parsed_answer
from flowtrace.evaluation.prompt import (
    PROMPT_VERSION,
    STANDARD_SYSTEM_PROMPT,
    build_model_payload,
    compute_prompt_hash,
)
from flowtrace.evaluation.providers import (
    AnthropicProvider,
    BaseModelProvider,
    GeminiProvider,
    MockProvider,
    OpenAIProvider,
    ProviderCredentialError,
    ProviderError,
    UnsupportedCapabilityError,
    create_provider,
    list_provider_statuses,
)
from flowtrace.evaluation.reports import generate_experiment_report
from flowtrace.evaluation.runner import (
    build_dry_run_plan,
    expand_modes,
    resume_experiment,
    run_evaluation,
)
from flowtrace.evaluation.sampler import sample_benchmark_tasks, sample_twin_pairs
from flowtrace.evaluation.store import ExperimentStore

__all__ = [
    "PROMPT_VERSION",
    "STANDARD_SYSTEM_PROMPT",
    "AnthropicProvider",
    "BaseModelProvider",
    "ExperimentStore",
    "GeminiProvider",
    "MetricRatio",
    "MockProvider",
    "ModelPredictionRecord",
    "OpenAIProvider",
    "PairEvaluationMetrics",
    "ProviderCredentialError",
    "ProviderError",
    "UnsupportedCapabilityError",
    "build_dry_run_plan",
    "build_model_payload",
    "classify_single_task_failure",
    "compute_experiment_analytics",
    "compute_pair_evaluation_metrics",
    "compute_prompt_hash",
    "create_provider",
    "derive_pair_outcome_rows",
    "expand_modes",
    "extract_representative_failures",
    "generate_experiment_report",
    "list_provider_statuses",
    "parse_model_response",
    "resume_experiment",
    "run_evaluation",
    "sample_benchmark_tasks",
    "sample_twin_pairs",
    "score_parsed_answer",
]
