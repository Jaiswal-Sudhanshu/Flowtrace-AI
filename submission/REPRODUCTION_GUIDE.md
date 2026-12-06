# FlowTrace AI — Benchmark Reproduction & Execution Guide

All dataset generation, dual-solver verification, counterfactual twin construction, mutation testing, deterministic evaluation checks, and dashboard exploration run **100% offline with zero API keys required**.

## 1. Quick Offline Demonstration (One Command, ~5–10 Seconds)

Generates a fresh self-contained demonstration workspace (`12` scenes, `60` validated tasks, `20` counterfactual twins, `mutation-test`, deterministic `MOCK` infrastructure reports, and `reproduction_summary.json`):

```bash
python -m flowtrace reproduce --profile quick --seed 42 --output artifacts/repro_quick --overwrite
```

## 2. Full Submitted Benchmark Reproduction

Reproduces the complete submitted benchmark scale (`30` scenes with contact sheet, `300` tasks, `100` counterfactual twin pairs, `69`-case mutation validation, and deterministic mock baseline reports):

```bash
python -m flowtrace reproduce --profile full --seed 42 --output artifacts/repro_full --overwrite
```

Or run each CLI stage individually against `datasets/`:

```bash
python -m flowtrace generate-scenes --count 30 --seed 42 --difficulty mixed --output datasets/phase02_demo --contact-sheet --overwrite
python -m flowtrace generate-tasks --scenes datasets/phase02_demo --count 300 --seed 42 --output datasets/phase03_benchmark --overwrite
python -m flowtrace validate-tasks --dataset datasets/phase03_benchmark
python -m flowtrace generate-twins --dataset datasets/phase03_benchmark --count 100 --seed 42 --output datasets/phase04_twins --overwrite
python -m flowtrace validate-twins --dataset datasets/phase04_twins
python -m flowtrace mutation-test --dataset datasets/phase04_twins --output reports/final_mutation_report.json
```

## 3. Running the Production Full-Stack Dashboard

### Option A: Docker Compose (Single Command, No Local Python/Node Setup)

```bash
docker compose up --build
```

Then open `http://127.0.0.1:8000/`. External API credentials are optional and not required for startup or offline inspection.

### Option B: Native Local Execution

```bash
python -m venv .venv
# Windows: .\.venv\Scripts\Activate.ps1  |  Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[dev]"

# Terminal 1 (Backend API + built production frontend if frontend/dist exists)
python -m uvicorn flowtrace.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2 (Frontend Vite dev server with /api proxy -> :8000)
cd frontend
npm ci
npm run dev
```

## 4. Authorized Live Model Evaluation Commands (Optional)

Always inspect request budgets with `--dry-run` first before setting live provider credentials in `.env`:

```bash
# Stage A (5-task smoke test, 5 requests)
python -m flowtrace evaluate --dataset datasets/phase03_benchmark --provider gemini --model gemini-3.5-flash-lite --count 5 --mode image --seed 42 --max-requests 5

# Stage B (20 matched image vs. question-only tasks, 40 requests)
python -m flowtrace evaluate --dataset datasets/phase03_benchmark --provider gemini --model gemini-3.5-flash-lite --count 20 --mode both --seed 42 --max-requests 40

# Stage C (15 counterfactual twin pairs, 27 deduplicated requests under max-requests 30)
python -m flowtrace evaluate-twins --dataset datasets/phase04_twins --provider gemini --model gemini-3.5-flash-lite --pairs 15 --seed 42 --max-requests 30
```
