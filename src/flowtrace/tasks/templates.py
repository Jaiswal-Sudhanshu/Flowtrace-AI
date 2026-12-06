"""Deterministic natural-language question templates and model-facing format instructions."""

from __future__ import annotations

import hashlib
import json

from flowtrace.schemas.question import GraphMode, QuestionFamily, QuestionSpec
from flowtrace.schemas.scene import ComponentState, ComponentType
from flowtrace.schemas.task import UNREACHABLE_SENTINEL, AnswerType

OPERATING_RULES_SUMMARY = (
    "FlowTrace Simplified Connectivity Rules: "
    "(1) Flow follows directed pipeline arrows only and cannot travel backward. "
    "(2) Pipeline crossings marked with a bridge arc (no junction dot) do not connect. "
    "(3) Operational flow requires ACTIVE tanks/check-valves/junctions/filters, ON pumps, "
    "and OPEN isolation valves; CLOSED/OFF/FAULT/BLK/EMPTY/ISOL states block flow."
)

_TYPE_PLURAL: dict[ComponentType, str] = {
    ComponentType.SOURCE_TANK: "source tanks",
    ComponentType.DESTINATION_TANK: "destination tanks",
    ComponentType.PUMP: "pumps",
    ComponentType.VALVE: "isolation valves",
    ComponentType.CHECK_VALVE: "directional check valves",
    ComponentType.JUNCTION: "junctions",
    ComponentType.FILTER: "inline filters",
}

_TYPE_SINGULAR: dict[ComponentType, str] = {
    ComponentType.SOURCE_TANK: "source tank",
    ComponentType.DESTINATION_TANK: "destination tank",
    ComponentType.PUMP: "pump",
    ComponentType.VALVE: "isolation valve",
    ComponentType.CHECK_VALVE: "check valve",
    ComponentType.JUNCTION: "junction",
    ComponentType.FILTER: "inline filter",
}


def build_response_format_instructions(
    answer_type: AnswerType,
    *,
    choices: list[str] | None = None,
) -> str:
    """Build strict JSON response-format instructions paired with operating rules."""
    if answer_type == AnswerType.BOOLEAN:
        fmt = 'Return ONLY valid JSON: {"answer": true} or {"answer": false}.'
    elif answer_type == AnswerType.INTEGER:
        fmt = 'Return ONLY valid JSON with an integer value: {"answer": 3}.'
    elif answer_type == AnswerType.CATEGORICAL:
        opts = ", ".join(f'"{c}"' for c in (choices or []))
        fmt = (
            f'Return ONLY valid JSON choosing one state ({opts}): {{"answer": "<state>"}}.'
            if opts
            else 'Return ONLY valid JSON with the state string: {"answer": "<state>"}.'
        )
    elif answer_type == AnswerType.HOP_COUNT:
        fmt = (
            'Return ONLY valid JSON with a non-negative integer hop count, or '
            f'"{UNREACHABLE_SENTINEL}" if no operational path exists: '
            '{"answer": 4} or {"answer": "UNREACHABLE"}.'
        )
    elif answer_type == AnswerType.COMPONENT_ID:
        fmt = 'Return ONLY valid JSON with a single component ID: {"answer": "V01"}.'
    elif answer_type == AnswerType.COMPONENT_SET:
        fmt = (
            'Return ONLY valid JSON with a list of component IDs '
            '(or [] if none): {"answer": ["T02", "T03"]}.'
        )
    elif answer_type == AnswerType.COMPONENT_PATH:
        fmt = (
            'Return ONLY valid JSON with the ordered list of component IDs '
            'from source to destination: {"answer": ["T01", "P01", "T02"]}.'
        )
    else:
        raise ValueError(f"Unsupported answer_type: {answer_type!r}.")

    return f"{OPERATING_RULES_SUMMARY} {fmt}"


def render_question_text(spec: QuestionSpec) -> str:
    """Deterministically generate natural-language wording from a QuestionSpec."""
    family = spec.question_family
    tpl = spec.template_id
    params = spec.parameters

    if family == QuestionFamily.COMPONENT_COUNTING:
        ctype = ComponentType(params["component_type"])
        plural = _TYPE_PLURAL[ctype]
        raw_state = params.get("state")
        if raw_state is None:
            if tpl == "count_total_v2":
                return f"Count the total number of {plural} depicted in the schematic."
            return f"How many {plural} are shown in the diagram?"
        state = ComponentState(raw_state).value.upper()
        return f"How many {plural} in the {state} state are depicted in the diagram?"

    if family == QuestionFamily.STATE_RECOGNITION:
        ctype = ComponentType(params["component_type"])
        singular = _TYPE_SINGULAR[ctype]
        cid = spec.target_id or spec.relevant_component_ids[0]
        choices = params.get("allowed_choices") or []
        if ctype == ComponentType.VALVE and set(choices) == {"open", "closed"}:
            return f"Is isolation valve {cid} depicted as open or closed?"
        if ctype == ComponentType.PUMP and set(choices) == {"on", "off"}:
            return f"Is pump {cid} depicted as on or off?"
        opts = ", ".join(choices)
        return f"What is the depicted operating state of {singular} {cid} ({opts})?"

    if family == QuestionFamily.DIRECT_CONNECTIVITY:
        direction = str(params.get("direction", "downstream"))
        ctype_str = (
            _TYPE_SINGULAR[ComponentType(params["source_type"])]
            if "source_type" in params
            else "component"
        )
        if direction == "downstream":
            return (
                f"Ignoring operating states, which components are directly connected "
                f"one hop downstream of {ctype_str} {spec.source_id}?"
            )
        return (
            f"Ignoring operating states, which components feed directly (one hop upstream) "
            f"into {ctype_str} {spec.source_id}?"
        )

    if family == QuestionFamily.PHYSICAL_REACHABILITY:
        return (
            f"Ignoring component operating states, which destination tanks are reachable "
            f"from source tank {spec.source_id} via directed pipeline paths?"
        )

    if family == QuestionFamily.OPERATIONAL_REACHABILITY:
        return (
            f"Under the depicted component operating states, which destination tanks can "
            f"receive flow from source tank {spec.source_id}?"
        )

    if family == QuestionFamily.MULTI_HOP_PATH:
        return (
            f"What is the minimum number of pipeline connections required to reach "
            f"destination tank {spec.target_id} from source tank {spec.source_id} through "
            f"operational components? Answer with an integer or \"UNREACHABLE\"."
        )

    if family == QuestionFamily.ALTERNATIVE_ROUTING:
        mode_phrase = (
            "through operational components"
            if spec.graph_mode == GraphMode.OPERATIONAL
            else "ignoring operating states"
        )
        return (
            f"Are there at least two distinct simple directed paths from {spec.source_id} "
            f"to {spec.target_id} {mode_phrase}?"
        )

    if family == QuestionFamily.CRITICAL_COMPONENT:
        cand_type = ComponentType(params.get("candidate_type", ComponentType.VALVE.value))
        if cand_type == ComponentType.PUMP:
            return (
                f"Which currently ON pumps would individually make destination tank "
                f"{spec.target_id} unreachable from source tank {spec.source_id} if turned OFF?"
            )
        return (
            f"Which currently OPEN isolation valves would individually make destination tank "
            f"{spec.target_id} unreachable from source tank {spec.source_id} if closed?"
        )

    if family == QuestionFamily.DIRECTED_CYCLE_DETECTION:
        if spec.graph_mode == GraphMode.OPERATIONAL:
            return (
                "Does the schematic contain at least one directed cycle (recirculation loop) "
                "formed entirely by operational components?"
            )
        return (
            "Ignoring component operating states, does the depicted pipeline network "
            "contain at least one directed cycle (recirculation loop)?"
        )

    if family == QuestionFamily.UPSTREAM_DEPENDENCY:
        return (
            f"Under the depicted component operating states, which source tanks can "
            f"supply flow to destination tank {spec.target_id}?"
        )

    if family == QuestionFamily.UNIQUE_SHORTEST_PATH:
        return (
            f"List the exact ordered sequence of component identifiers along the unique "
            f"shortest operational path (by pipeline edge count) from {spec.source_id} "
            f"to {spec.target_id}."
        )

    raise ValueError(f"Unsupported question family: {family!r}.")


def compute_semantic_fingerprint(scene_id: str, spec: QuestionSpec) -> str:
    """Compute a wording-invariant semantic fingerprint for duplicate task detection.

    Excludes `template_id` so paraphrased questions over the same scene and spec
    collide on the same fingerprint.
    """
    canonical = {
        "scene_id": scene_id,
        "question_family": spec.question_family.value,
        "graph_mode": spec.graph_mode.value,
        "answer_type": spec.answer_type.value,
        "source_id": spec.source_id,
        "target_id": spec.target_id,
        "relevant_component_ids": sorted(spec.relevant_component_ids),
        "parameters": spec.parameters,
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_opaque_task_id(semantic_fingerprint: str) -> str:
    """Derive an opaque task identifier that never leaks reference answers."""
    return f"ft_{semantic_fingerprint[:14]}"
