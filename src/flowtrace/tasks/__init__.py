"""Visual question specifications, deterministic templates, and task factory."""

from flowtrace.tasks.complexity import compute_task_complexity
from flowtrace.tasks.factory import (
    TaskGenerationError,
    generate_benchmark_tasks,
    generate_eligible_specs_for_scene,
)
from flowtrace.tasks.templates import (
    OPERATING_RULES_SUMMARY,
    build_response_format_instructions,
    compute_opaque_task_id,
    compute_semantic_fingerprint,
    render_question_text,
)

__all__ = [
    "OPERATING_RULES_SUMMARY",
    "TaskGenerationError",
    "build_response_format_instructions",
    "compute_opaque_task_id",
    "compute_semantic_fingerprint",
    "compute_task_complexity",
    "generate_benchmark_tasks",
    "generate_eligible_specs_for_scene",
    "render_question_text",
]
