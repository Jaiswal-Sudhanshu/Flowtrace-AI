# FlowTrace AI — Experiment Report (`exp_708d813ce451`)

> **LIVE MULTIMODAL EVALUATION EXPERIMENT**

## 1. Research Objectives & Methodology
FlowTrace AI evaluates whether multimodal models genuinely parse visual component states, directed flow topology, and causal interventions rather than relying on linguistic shortcuts. Reference ground truth is computed deterministically via two independent solvers without LLM participation.

## 2. Experiment Configuration & Provenance
- **Execution Kind**: `LIVE`
- **Provider**: `gemini`
- **Requested Model**: `gemini-3.5-flash-lite`
- **Returned Model**: `gemini-3.5-flash-lite`
- **Status**: `completed`
- **Dataset**: `bmk_29aaaa2aa774` (`benchmark`, checksum `a907bb2f65ffe42b028edaa02d1aa459ab222ed8f0fbc2455ad11bbf0ab7b0c5`)
- **Sampling**: `balanced`, seed=`42`, selected tasks=`5`, selected pairs=`0`
- **Prompt Version / Hash**: `flowtrace_eval_v1.0` / `2b951a410e837c3a`
- **Usage**: attempts=`5`, succeeded=`5`, failed=`0`, retries=`0`, cost=`unknown`

## 3. Dataset & Validator Verification Evidence
- Validation report present at `datasets/phase03_benchmark/validation_report.json`.

## 4. Mode Performance Summary
| Mode | Valid Accuracy | End-to-End Accuracy | Completion Rate | Macro Family Acc | Invalid Rate | API Fail Rate | Mean Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `image` | 80.0% (4/5) | 80.0% (4/5) | 100.0% (5/5) | 80.0% | 0.0% (0/5) | 0.0% (0/5) | 2908.3 |

## 7. Failure Classification Summary
| Failure Category | Count |
| :--- | :---: |
| `multi_hop_path_error` | 1 |

### Representative Failure Cases (Truncated Sample)
- **`multi_hop_path_error`** (`ft_2028a84ddcad62`, `multi_hop_path`, mode=`image`, image=`images/scene_000001.png`): ref=`5` vs parsed=`7`

## 8. Limitations & Reproduction
- FlowTrace evaluates simplified directed connectivity reasoning rather than physical hydraulic or thermodynamic simulation.
- Positive image-minus-text grounding gain indicates reliance on visual input but does not alone prove full causal comprehension.
- Reproduce report export: `python -m flowtrace report --experiment exp_708d813ce451 --output <dir>`
