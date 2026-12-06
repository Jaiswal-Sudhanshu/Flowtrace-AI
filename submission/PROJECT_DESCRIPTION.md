# FlowTrace AI — Submission Description & Metadata

## Short Project Title
FlowTrace AI

## One-Line Pitch
*Seeing is not understanding.* An automated, zero-LLM visual task factory and counterfactual evaluation lab for industrial diagram connectivity reasoning.

## Project Summary (~100 Words)
FlowTrace AI is a reproducible Track 2 visual benchmark designed to test whether multimodal AI models genuinely understand component operating states and directed connectivity rather than relying on surface label heuristics. Starting from deterministic seeds, FlowTrace generates simplified industrial process diagrams across six topology families and five difficulty levels, compiles 11 families of visual reasoning questions, cross-verifies answers using two independent non-LLM solvers (`NetworkXSolver` and pure-Python `NativePythonSolver`), and constructs layout-invariant counterfactual twins paired with a self-testing mutation validation laboratory and an interactive React + FastAPI research dashboard.

## Technical Description (~250 Words)
Static VQA benchmarks often conflate object recognition with structural reasoning, allowing models to guess answers from frequency priors or OCR labels. FlowTrace AI solves this by automating the entire synthetic benchmark lifecycle with strict determinism and zero ground-truth leakage.

First, a seeded topology synthesizer (`flowtrace.generator`) constructs directed industrial graphs spanning `linear`, `parallel_branching`, `bypass`, `converging`, `multi_stage`, and `recirculation` topologies and routes pipelines via obstacle-aware orthogonal A* with explicit non-connecting bridge arcs. A programmatic SVG and `resvg-py` PNG renderer produces monochrome-safe schematics across three visual themes (`engineering`, `monochrome`, `blueprint`). Second, FlowTrace's visual question factory builds 300 accepted benchmark tasks (`bmk_29aaaa2aa774`) from 1,558 eligible solved candidates across 11 reasoning families (`component_counting`, `state_recognition`, `direct_connectivity`, `physical_reachability`, `operational_reachability`, `multi_hop_path`, `alternative_routing`, `critical_component`, `directed_cycle_detection`, `upstream_dependency`, and `unique_shortest_path`). Ground truth is independently cross-validated by a NetworkX solver and an unrelated pure-Python solver, achieving `1,558/1,558` (`100.0%`) candidate agreement and `300/300` exported task agreement.

Third, FlowTrace's Counterfactual Twin Engine builds 100 validated layout-invariant pairs (`50` answer-changing semantic, `20` answer-preserving controls, `30` appearance-only) with NumPy pixel diff masks. Finally, the Mutation Validation Laboratory kills `57/57` injected validator faults (`1.0000` mutation score, `0/10` control false rejections). A FastAPI + React dashboard exposes all artifacts alongside strict `LIVE` vs. `MOCK` model analytics (`gemini-3.5-flash-lite` Stage A smoke `5/5` completed, `80.0%` accuracy).

## Key Innovation
Layout-invariant Counterfactual & Appearance Twins paired with dual independent non-LLM solvers and a `1.0000`-score Mutation Validation Laboratory, proving both causal visual sensitivity and benchmark validator rigor.

## Practical Application
Pre-deployment quality assurance for engineering/industrial diagram VLM assistants, diagnostic schematic comprehension stress testing, and regression detection across visual style shifts vs. operating state transitions. *(Note: simplified directed connectivity benchmark—not a hydraulic simulator or certified industrial safety system.)*

## Technology Stack
- **Backend & Core Benchmark**: Python `>=3.11` (verified `3.14.5` & CI `3.11`/`3.12`), Pydantic v2, NetworkX, NumPy, Pillow, `resvg-py`, Typer, FastAPI, Uvicorn, SQLite, Official Google GenAI / Anthropic / OpenAI SDKs.
- **Frontend Dashboard**: React 19, TypeScript, Vite 6, Tailwind CSS 3, Recharts, Lucide React.
- **Testing, Linting & Packaging**: Pytest (`94` passing tests), Ruff, Multi-stage Docker + Docker Compose.

## Actual Benchmark Statistics (From `FINAL_FACTS.json`)
- **Source Scenes**: `30` (`ds_b0c206b6a40c`, avg `19.13` nodes / `18.77` edges)
- **Accepted Benchmark Tasks**: `300` across `11` question families (`1,558` enumerated candidates, `0` validation failures, `1,258` unselected balanced pool)
- **Accepted Counterfactual Twin Pairs**: `100` (`50` answer-changing, `20` answer-preserving controls, `30` appearance-only)
- **Independent Solver Agreement**: `1,558/1,558` (`100.0%`) pool | `300/300` (`100.0%`) exported
- **Mutation Score**: `57/57` (`1.0000`) applicable killed | `0/10` (`0.0000`) control false rejections
- **Live Model Smoke Result**: `gemini-3.5-flash-lite` (`exp_708d813ce451`, `n=5` image): `5/5` completed, `4/5` (`80.0%`) accuracy

## Links & Submission Status
- **GitHub Repository URL**: https://github.com/Jaiswal-Sudhanshu/Flowtrace-AI
- **Demonstration Video URL**: `[MANUAL: Insert recorded walkthrough link after screen-recording DEMO_SCRIPT.md]`
- **Live Hosted URL (if deployed remotely)**: `[MANUAL: Optional — local Docker Compose serves full-stack app at http://127.0.0.1:8000/]`
