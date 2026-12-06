# FlowTrace AI — Experiment Report (`exp_58b2a390dff0`)

> **LIVE MULTIMODAL EVALUATION EXPERIMENT**

## 1. Research Objectives & Methodology
FlowTrace AI evaluates whether multimodal models genuinely parse visual component states, directed flow topology, and causal interventions rather than relying on linguistic shortcuts. Reference ground truth is computed deterministically via two independent solvers without LLM participation.

## 2. Experiment Configuration & Provenance
- **Execution Kind**: `LIVE`
- **Provider**: `anthropic`
- **Requested Model**: `claude-sonnet-4-20250514`
- **Returned Model**: `N/A`
- **Status**: `completed`
- **Dataset**: `bmk_29aaaa2aa774` (`benchmark`, checksum `a907bb2f65ffe42b028edaa02d1aa459ab222ed8f0fbc2455ad11bbf0ab7b0c5`)
- **Sampling**: `balanced`, seed=`42`, selected tasks=`5`, selected pairs=`0`
- **Prompt Version / Hash**: `flowtrace_eval_v1.0` / `2b951a410e837c3a`
- **Usage**: attempts=`5`, succeeded=`0`, failed=`5`, retries=`0`, cost=`unknown`

## 3. Dataset & Validator Verification Evidence
- Validation report present at `datasets/phase03_benchmark/validation_report.json`.

## 4. Mode Performance Summary
| Mode | Valid Accuracy | End-to-End Accuracy | Completion Rate | Macro Family Acc | Invalid Rate | API Fail Rate | Mean Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `image` | N/A (0/0) | 0.0% (0/5) | 0.0% (0/5) | 0.0% | 0.0% (0/5) | 100.0% (5/5) | 44530.3 |

## 7. Failure Classification Summary
| Failure Category | Count |
| :--- | :---: |
| `execution_failure` | 5 |

### Representative Failure Cases (Truncated Sample)
- **`execution_failure`** (`ft_08c555910aa886`, `operational_reachability`, mode=`image`, image=`images/scene_000015.png`): ref=`['T02', 'T03']` vs parsed=`None`
- **`execution_failure`** (`ft_2028a84ddcad62`, `multi_hop_path`, mode=`image`, image=`images/scene_000001.png`): ref=`5` vs parsed=`None`
- **`execution_failure`** (`ft_2e7398e7dfe277`, `alternative_routing`, mode=`image`, image=`images/scene_000004.png`): ref=`True` vs parsed=`None`

## 8. Limitations & Reproduction
- FlowTrace evaluates simplified directed connectivity reasoning rather than physical hydraulic or thermodynamic simulation.
- Positive image-minus-text grounding gain indicates reliance on visual input but does not alone prove full causal comprehension.
- Reproduce report export: `python -m flowtrace report --experiment exp_58b2a390dff0 --output <dir>`
