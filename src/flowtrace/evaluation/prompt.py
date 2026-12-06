"""Versioned prompt templates and strictly isolated model payload builders."""

from __future__ import annotations

import hashlib
from pathlib import Path

from flowtrace.schemas.evaluation import EvaluationMode, ProviderCallRequest
from flowtrace.schemas.task import ModelFacingTask

PROMPT_VERSION = "flowtrace_eval_v1.0"

STANDARD_SYSTEM_PROMPT = (
    "You are interpreting a simplified industrial process diagram. "
    "Follow the operating rules provided with the task. "
    "Answer the question using the available evidence. "
    "Return only a valid JSON object containing the answer in the requested format.\n\n"
    "Example response:\n"
    '{"answer": ["T02", "T03"]}'
)

_IMAGE_USER_TEMPLATE = (
    "Task ID: {task_id}\n"
    "Question: {question}\n"
    "Rules & Format Instructions:\n"
    "{response_format_instructions}\n\n"
    "Inspect the attached diagram and return ONLY a valid JSON object matching the format."
)

_QUESTION_ONLY_USER_TEMPLATE = (
    "Task ID: {task_id}\n"
    "Note: No diagram image is provided for this evaluation mode.\n"
    "Question: {question}\n"
    "Rules & Format Instructions:\n"
    "{response_format_instructions}\n\n"
    "Return ONLY a valid JSON object matching the requested format."
)


def compute_prompt_hash(
    *,
    system_prompt: str = STANDARD_SYSTEM_PROMPT,
    prompt_version: str = PROMPT_VERSION,
) -> str:
    """Return deterministic SHA-256 hex digest of prompt version and templates."""
    payload = "\n---\n".join(
        [prompt_version, system_prompt, _IMAGE_USER_TEMPLATE, _QUESTION_ONLY_USER_TEMPLATE]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def build_model_payload(
    task: ModelFacingTask,
    *,
    dataset_dir: Path,
    evaluation_mode: EvaluationMode,
    max_output_tokens: int,
    timeout_seconds: float,
) -> ProviderCallRequest:
    """Build a strictly isolated provider request from ModelFacingTask only.

    Rejects non-ModelFacingTask inputs and ensures QUESTION_ONLY mode never
    loads or leaks image bytes, scene topology, or ground-truth metadata.
    """
    if not isinstance(task, ModelFacingTask):
        raise TypeError(
            f"build_model_payload requires ModelFacingTask, got {type(task).__name__}."
        )

    instructions = (
        task.response_format_instructions.strip()
        or 'Return ONLY valid JSON: {"answer": ...}'
    )

    if evaluation_mode == EvaluationMode.IMAGE:
        resolved_img = (dataset_dir / task.image_path).resolve()
        dataset_root = dataset_dir.resolve()
        if dataset_root not in resolved_img.parents:
            raise ValueError(f"Unsafe task.image_path escaping dataset root: {task.image_path!r}")
        if not resolved_img.is_file():
            raise FileNotFoundError(f"Task image not found: {resolved_img}")
        image_bytes: bytes | None = resolved_img.read_bytes()
        user_prompt = _IMAGE_USER_TEMPLATE.format(
            task_id=task.task_id,
            question=task.question,
            response_format_instructions=instructions,
        )
    else:
        image_bytes = None
        user_prompt = _QUESTION_ONLY_USER_TEMPLATE.format(
            task_id=task.task_id,
            question=task.question,
            response_format_instructions=instructions,
        )

    return ProviderCallRequest(
        task_id=task.task_id,
        evaluation_mode=evaluation_mode,
        answer_type=task.answer_type,
        system_prompt=STANDARD_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        image_bytes=image_bytes,
        image_media_type="image/png",
        max_output_tokens=max_output_tokens,
        timeout_seconds=timeout_seconds,
    )
