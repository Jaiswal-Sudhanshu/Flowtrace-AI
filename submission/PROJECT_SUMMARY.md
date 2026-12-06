# FlowTrace AI — Project Summary

> **Seeing is not understanding.**

**Innodata AI Hackathon — Track 2: Visual Problem & Model Evaluation**

## Problem Statement
Multimodal models routinely achieve strong scores on static diagram benchmarks by exploiting textual priors, OCR label matching, or superficial visual heuristics rather than reasoning about directed connectivity and operating states. In engineering diagnostics, misreading a single closed isolation valve, disabled pump, or reversed check valve flips downstream operational reachability.

## Core Contribution
FlowTrace AI is an automated, deterministic synthetic visual reasoning benchmark and counterfactual evaluation lab that avoids all LLM involvement in ground truth construction:

1. **Procedural Synthetic Diagram Factory (`flowtrace.generator`, `flowtrace.renderer`)**:
   - Generates reproducible scenes from explicit SHA-256 derived seeds (`flowtrace.seed`) across 6 industrial topology families (`linear`, `parallel_branching`, `bypass`, `converging`, `multi_stage`, `recirculation`) and 5 structural difficulty levels (`L1`–`L5`).
   - Uses obstacle-aware orthogonal A* routing and monochrome-safe SVG/PNG rendering (`engineering`, `monochrome`, `blueprint`) with bridge-arc crossings and explicit state markers.
2. **Dual Independent Deterministic Solvers (`flowtrace.reasoning`)**:
   - Primary `NetworkXSolver` is cross-checked by a completely independent pure-Python `NativePythonSolver` (zero NetworkX imports, separate BFS/DFS implementations).
   - Verified `1,558 / 1,558` (`100.0%`) candidate pool consensus and `300 / 300` (`100.0%`) exported dataset consensus (`0` disagreements).
3. **Counterfactual Twin Engine (`flowtrace.counterfactual`)**:
   - Evaluates genuine causal visual sensitivity rather than surface guessing via 100 validated layout-invariant pairs (`50` Category A answer-changing semantic, `20` Category B answer-preserving controls, `30` Category C appearance-only perturbations) with verified Pillow/NumPy visual diff masks.
4. **Self-Testing Mutation Laboratory (`flowtrace.validation.mutation_lab`)**:
   - Injects controlled faults into ground-truth answers, topology invariants, SVG/PNG renders, twin constraints, and patched solver bugs: `57 / 57` applicable faults killed (`1.0000` mutation score), `2` equivalent mutations, `0 / 10` control false rejections.
5. **Isolated Multimodal Evaluation & Research Dashboard (`flowtrace.evaluation`, `flowtrace.api`, `frontend/`)**:
   - Enforces leakage-free `ModelFacingTask` payloads, strict outer-fenced JSON parsing, SQLite provenance, strict `LIVE` vs. `MOCK` separation, and a carbon-graphite React/FastAPI research dashboard with a deterministic zero-LLM Scene Playground.

## Genuine Observed Findings (To Date)
- **Gemini Live Stage A Smoke Test (`exp_708d813ce451`, `gemini-3.5-flash-lite`, `n=5`, `seed=42`, image mode)**: `5/5` valid JSON completions (`0` API failures, mean latency `2,908.3 ms`), **`80.0%` (`4/5`)** accuracy (`operational_reachability`, `alternative_routing`, `state_recognition`, `component_counting` correct; failed `multi_hop_path` `ft_2028a84ddcad62`, predicting `7` vs. reference `5`).
- **Blocked/Unsupported Probes**: `gemini-2.5-flash` (`exp_65c4ee542078`) returned HTTP `404 NOT_FOUND` (retired for new keys); `claude-sonnet-4-20250514` (`exp_58b2a390dff0`) returned HTTP `403 PermissionDeniedError` (token entitlement); `OPENAI_API_KEY` is unset.
