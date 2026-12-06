"""Counterfactual Twin Engine package for FlowTrace AI."""

from flowtrace.counterfactual.audit import write_twin_audit_gallery
from flowtrace.counterfactual.diff import SemanticDiffReport, verify_semantic_and_layout_invariance
from flowtrace.counterfactual.generator import TwinGenerationError, generate_twin_dataset
from flowtrace.counterfactual.operators import (
    AppearanceInterventionResult,
    InterventionError,
    SemanticInterventionResult,
    apply_appearance_intervention,
    apply_bypass_availability_intervention,
    apply_direction_reversal_intervention,
    apply_pump_state_intervention,
    apply_valve_state_intervention,
    find_bypass_valve_ids,
    find_reversible_connection_ids,
)
from flowtrace.counterfactual.visual_diff import compute_visual_diff

__all__ = [
    "AppearanceInterventionResult",
    "InterventionError",
    "SemanticDiffReport",
    "SemanticInterventionResult",
    "TwinGenerationError",
    "apply_appearance_intervention",
    "apply_bypass_availability_intervention",
    "apply_direction_reversal_intervention",
    "apply_pump_state_intervention",
    "apply_valve_state_intervention",
    "compute_visual_diff",
    "find_bypass_valve_ids",
    "find_reversible_connection_ids",
    "generate_twin_dataset",
    "verify_semantic_and_layout_invariance",
    "write_twin_audit_gallery",
]
