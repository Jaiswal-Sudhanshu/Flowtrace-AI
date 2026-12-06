"""Strict deterministic model response parser and answer checker."""

from __future__ import annotations

import json
import re
from typing import Any

from flowtrace.schemas.evaluation import ParsedAnswerResult
from flowtrace.schemas.task import (
    UNREACHABLE_SENTINEL,
    AnswerType,
    _validate_answer_value,
    compare_answers,
)

# Outer markdown code fence only (does not extract substrings embedded in prose)
_OUTER_FENCE_RE = re.compile(r"^```(?:json)?\s*\n(.*?)\n?```$", re.DOTALL | re.IGNORECASE)
# Component IDs follow FlowTrace naming conventions (e.g. T01, P02, V03, CV01, J01, F01)
_COMPONENT_ID_RE = re.compile(r"^(?:T|P|V|CV|J|F)\d{2,}$")


def _strip_single_outer_fence(raw_text: str) -> str:
    """Strip at most one matching outer Markdown code fence without guessing prose substrings."""
    text = raw_text.strip()
    match = _OUTER_FENCE_RE.match(text)
    if match:
        return match.group(1).strip()
    return text


def parse_model_response(
    raw_text: str | None,
    answer_type: AnswerType,
) -> ParsedAnswerResult:
    """Strictly parse a model response JSON object and validate its answer type.

    Policy applied uniformly across all providers:
    - Accepts raw JSON object or a single outer ```json ... ``` fenced block.
    - Never searches arbitrary substrings inside free-form prose.
    - Requires a JSON object containing the key `"answer"`.
    - Validates types strictly (e.g. bool vs int distinction, valid component ID syntax).
    """
    if raw_text is None or not raw_text.strip():
        return ParsedAnswerResult(valid=False, error_reason="empty_response")

    candidate = _strip_single_outer_fence(raw_text)
    try:
        obj = json.loads(candidate)
    except json.JSONDecodeError as exc:
        return ParsedAnswerResult(valid=False, error_reason=f"invalid_json: {exc.msg}")

    if not isinstance(obj, dict):
        return ParsedAnswerResult(
            valid=False,
            error_reason=f"expected_json_object, got {type(obj).__name__}",
        )
    if "answer" not in obj:
        return ParsedAnswerResult(valid=False, error_reason="missing_answer_key")

    value: Any = obj["answer"]

    if answer_type == AnswerType.INTEGER and (
        isinstance(value, bool) or not isinstance(value, int)
    ):
        return ParsedAnswerResult(
            valid=False,
            error_reason=f"invalid_integer_type: {type(value).__name__}",
        )
    if answer_type == AnswerType.INTEGER and value < 0:
        return ParsedAnswerResult(valid=False, error_reason="negative_integer_answer")

    if answer_type == AnswerType.BOOLEAN and not isinstance(value, bool):
        return ParsedAnswerResult(
            valid=False,
            error_reason=f"invalid_boolean_type: {type(value).__name__}",
        )

    if answer_type == AnswerType.COMPONENT_ID:
        if not isinstance(value, str) or not _COMPONENT_ID_RE.match(value.strip()):
            return ParsedAnswerResult(
                valid=False,
                error_reason=f"invalid_component_id: {value!r}",
            )
        value = value.strip()

    if answer_type in (AnswerType.COMPONENT_SET, AnswerType.COMPONENT_PATH):
        if not isinstance(value, list):
            return ParsedAnswerResult(
                valid=False,
                error_reason=f"expected_list_for_{answer_type.value}, got {type(value).__name__}",
            )
        cleaned: list[str] = []
        for item in value:
            if not isinstance(item, str) or not _COMPONENT_ID_RE.match(item.strip()):
                return ParsedAnswerResult(
                    valid=False,
                    error_reason=f"invalid_component_id_item: {item!r}",
                )
            cleaned.append(item.strip())
        value = cleaned

    if answer_type == AnswerType.HOP_COUNT:
        if isinstance(value, str) and value.strip().upper() == UNREACHABLE_SENTINEL:
            value = UNREACHABLE_SENTINEL
        elif isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return ParsedAnswerResult(
                valid=False,
                error_reason=f"invalid_hop_count_value: {value!r}",
            )

    try:
        normalized = _validate_answer_value(answer_type, value)
    except ValueError as exc:
        return ParsedAnswerResult(valid=False, error_reason=str(exc))

    return ParsedAnswerResult(valid=True, parsed_answer=normalized)


def score_parsed_answer(
    answer_type: AnswerType,
    parsed_answer: Any,
    reference_answer: Any,
) -> bool:
    """Deterministically score a validated parsed answer against reference truth."""
    return compare_answers(answer_type, parsed_answer, reference_answer)
