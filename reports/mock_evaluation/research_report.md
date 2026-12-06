# FlowTrace AI — Experiment Report (`mock_93b073dd4329`)

> **MOCK INFRASTRUCTURE RUN — DO NOT TREAT AS FRONTIER MODEL FINDINGS**

## 1. Research Objectives & Methodology
FlowTrace AI evaluates whether multimodal models genuinely parse visual component states, directed flow topology, and causal interventions rather than relying on linguistic shortcuts. Reference ground truth is computed deterministically via two independent solvers without LLM participation.

## 2. Experiment Configuration & Provenance
- **Execution Kind**: `MOCK`
- **Provider**: `mock`
- **Requested Model**: `mock-vision-v1`
- **Returned Model**: `mock-vision-v1-mock`
- **Status**: `completed`
- **Dataset**: `bmk_29aaaa2aa774` (`benchmark`, checksum `a907bb2f65ffe42b028edaa02d1aa459ab222ed8f0fbc2455ad11bbf0ab7b0c5`)
- **Sampling**: `balanced`, seed=`42`, selected tasks=`20`, selected pairs=`0`
- **Prompt Version / Hash**: `flowtrace_eval_v1.0` / `2b951a410e837c3a`
- **Usage**: attempts=`40`, succeeded=`40`, failed=`0`, retries=`0`, cost=`unknown`

## 3. Dataset & Validator Verification Evidence
- Validation report present at `datasets/phase03_benchmark/validation_report.json`.

## 4. Mode Performance Summary
| Mode | Valid Accuracy | End-to-End Accuracy | Completion Rate | Macro Family Acc | Invalid Rate | API Fail Rate | Mean Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `image` | 25.0% (5/20) | 25.0% (5/20) | 100.0% (20/20) | 20.0% | 0.0% (0/20) | 0.0% (0/20) | 1.5 |
| `question_only` | 25.0% (5/20) | 25.0% (5/20) | 100.0% (20/20) | 20.0% | 0.0% (0/20) | 0.0% (0/20) | 1.5 |

## 5. Image-Enabled vs. Question-Only Ablation
- **Matched Tasks**: `20` (both valid: `20`, incomplete/failed: `0`)
- **Image-Enabled Accuracy**: 25.0% (5/20)
- **Question-Only Accuracy**: 25.0% (5/20)
- **Visual Grounding Gain**: `+0.00 pp`
- **Paired Agreement**: both correct=`5`, image-only correct=`0`, question-only correct=`0`, neither=`15`

## 7. Failure Classification Summary
| Failure Category | Count |
| :--- | :---: |
| `alternative_route_error` | 6 |
| `component_counting_error` | 4 |
| `critical_component_error` | 8 |
| `direct_connectivity_error` | 10 |
| `directed_cycle_detection_error` | 2 |

### Representative Failure Cases (Truncated Sample)
- **`directed_cycle_detection_error`** (`ft_12ebc3932c0b16`, `directed_cycle_detection`, mode=`image`, image=`images/scene_000004.png`): ref=`False` vs parsed=`True`
- **`directed_cycle_detection_error`** (`ft_12ebc3932c0b16`, `directed_cycle_detection`, mode=`question_only`, image=`images/scene_000004.png`): ref=`False` vs parsed=`True`
- **`critical_component_error`** (`ft_153392c4a91cfd`, `critical_component`, mode=`image`, image=`images/scene_000020.png`): ref=`['V02', 'V03']` vs parsed=`['T01']`
- **`critical_component_error`** (`ft_153392c4a91cfd`, `critical_component`, mode=`question_only`, image=`images/scene_000020.png`): ref=`['V02', 'V03']` vs parsed=`['T01']`
- **`critical_component_error`** (`ft_173b903483edc5`, `critical_component`, mode=`image`, image=`images/scene_000004.png`): ref=`['V02']` vs parsed=`['T01']`
- **`component_counting_error`** (`ft_308acadca32f5d`, `component_counting`, mode=`image`, image=`images/scene_000027.png`): ref=`4` vs parsed=`2`
- **`component_counting_error`** (`ft_308acadca32f5d`, `component_counting`, mode=`question_only`, image=`images/scene_000027.png`): ref=`4` vs parsed=`2`
- **`alternative_route_error`** (`ft_3cf2ead48f5e0d`, `alternative_routing`, mode=`image`, image=`images/scene_000030.png`): ref=`False` vs parsed=`True`

## 8. Limitations & Reproduction
- FlowTrace evaluates simplified directed connectivity reasoning rather than physical hydraulic or thermodynamic simulation.
- Positive image-minus-text grounding gain indicates reliance on visual input but does not alone prove full causal comprehension.
- Reproduce report export: `python -m flowtrace report --experiment mock_93b073dd4329 --output <dir>`
