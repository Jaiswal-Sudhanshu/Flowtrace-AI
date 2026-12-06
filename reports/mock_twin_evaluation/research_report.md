# FlowTrace AI — Experiment Report (`mock_775dbe689701`)

> **MOCK INFRASTRUCTURE RUN — DO NOT TREAT AS FRONTIER MODEL FINDINGS**

## 1. Research Objectives & Methodology
FlowTrace AI evaluates whether multimodal models genuinely parse visual component states, directed flow topology, and causal interventions rather than relying on linguistic shortcuts. Reference ground truth is computed deterministically via two independent solvers without LLM participation.

## 2. Experiment Configuration & Provenance
- **Execution Kind**: `MOCK`
- **Provider**: `mock`
- **Requested Model**: `mock-twin-v1`
- **Returned Model**: `mock-twin-v1-mock`
- **Status**: `completed`
- **Dataset**: `twins_ffaf547f9d0c` (`twins`, checksum `ffaf547f9d0c806e24dd56f19c98b3362d266ba6bc67f93aa929846cb4921162`)
- **Sampling**: `balanced`, seed=`42`, selected tasks=`33`, selected pairs=`20`
- **Prompt Version / Hash**: `flowtrace_eval_v1.0` / `2b951a410e837c3a`
- **Usage**: attempts=`33`, succeeded=`33`, failed=`0`, retries=`0`, cost=`unknown`

## 3. Dataset & Validator Verification Evidence
- Validation report present at `datasets/phase04_twins/validation_report.json`.

## 4. Mode Performance Summary
| Mode | Valid Accuracy | End-to-End Accuracy | Completion Rate | Macro Family Acc | Invalid Rate | API Fail Rate | Mean Latency (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `image` | 6.1% (2/33) | 6.1% (2/33) | 100.0% (33/33) | 8.3% | 0.0% (0/33) | 0.0% (0/33) | 1.5 |

## 6. Counterfactual Twin Evaluation Metrics
- **Total Sampled Pairs**: `20` (incomplete/failed pairs: `0`)
- **Baseline Original Accuracy**: 7.7% (1/13)
- **Semantic Twin Accuracy**: 6.2% (1/16)
- **Joint Pair Accuracy**: 5.0% (1/20)
- **Conditional Counterfactual Accuracy**: 0.0% (0/1)
- **Correct Answer-Change Rate**: 0.0% (0/8)
- **Incorrect Answer-Persistence Rate**: 100.0% (1/1)
- **Appearance Robustness**: N/A (0/0)
- **Answer-Preserving Control Accuracy**: 12.5% (1/8)
- **Answer-Preserving Consistency**: 100.0% (12/12)

## 7. Failure Classification Summary
| Failure Category | Count |
| :--- | :---: |
| `component_counting_error` | 2 |
| `component_state_recognition_error` | 2 |
| `critical_component_error` | 4 |
| `direct_connectivity_error` | 4 |
| `multi_hop_path_error` | 5 |
| `operational_reachability_error` | 5 |
| `physical_reachability_error` | 8 |
| `upstream_dependency_error` | 1 |

### Representative Failure Cases (Truncated Sample)
- **`counterfactual_answer_persistence`** (`ft_a3e0f62bd8471a`, `upstream_dependency`, mode=`image`, image=`images/img_b7918d6f4d95.png`): ref=`['T01']` vs parsed=`['T01']`
- **`operational_reachability_error`** (`ft_08c555910aa886`, `operational_reachability`, mode=`image`, image=`images/img_de7fad95b346.png`): ref=`['T02', 'T03']` vs parsed=`['T01']`
- **`multi_hop_path_error`** (`ft_0968721aeae0ff`, `multi_hop_path`, mode=`image`, image=`images/img_01f04af1f8c3.png`): ref=`5` vs parsed=`3`
- **`operational_reachability_error`** (`ft_0b7fd02f70a8a6`, `operational_reachability`, mode=`image`, image=`images/img_a715e5e523d6.png`): ref=`['T02']` vs parsed=`['T01']`
- **`multi_hop_path_error`** (`ft_206d3d9eae7040`, `multi_hop_path`, mode=`image`, image=`images/img_a715e5e523d6.png`): ref=`5` vs parsed=`3`
- **`multi_hop_path_error`** (`ft_3a4c0f603cc86a`, `multi_hop_path`, mode=`image`, image=`images/img_a20ac03fc5df.png`): ref=`UNREACHABLE` vs parsed=`3`
- **`physical_reachability_error`** (`ft_3c12f551f316b3`, `physical_reachability`, mode=`image`, image=`images/img_8bd2464ed6b3.png`): ref=`['T04', 'T05', 'T06']` vs parsed=`['T01']`
- **`direct_connectivity_error`** (`ft_3e7c8d6afc1b93`, `direct_connectivity`, mode=`image`, image=`images/img_b6b54dbc701a.png`): ref=`['T04']` vs parsed=`['T01']`

## 8. Limitations & Reproduction
- FlowTrace evaluates simplified directed connectivity reasoning rather than physical hydraulic or thermodynamic simulation.
- Positive image-minus-text grounding gain indicates reliance on visual input but does not alone prove full causal comprehension.
- Reproduce report export: `python -m flowtrace report --experiment mock_775dbe689701 --output <dir>`
