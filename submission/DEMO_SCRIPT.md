# FlowTrace AI — Three-Minute Demonstration Script

*Target duration: ~3:00 | Narration uses only verified facts in [`submission/FINAL_FACTS.json`](FINAL_FACTS.json). Note: Video has not been recorded/uploaded yet (`[MANUAL]` post-recording).*

---

**[0:00–0:20] Introduce the Industrial Visual Reasoning Problem**
- **On Screen**: Title slide / **Research Overview** view (`http://127.0.0.1:8000/`).
- **Narration**:
  > "Hello—this is FlowTrace AI: *Seeing is not understanding*, built for Track 2 of the Innodata AI Hackathon. When inspecting an engineering schematic, misreading one closed valve, stopped pump, or pipe crossing changes the operational flow answer completely. FlowTrace tests whether multimodal models actually understand diagram state and connectivity rather than guessing from text priors. Importantly, FlowTrace models simplified directed connectivity—it is not a hydraulic simulator or certified industrial safety system."

**[0:20–0:45] Research Overview & Benchmark Statistics**
- **On Screen**: Scroll KPI cards and interactive 6-stage pipeline on **Research Overview**.
- **Narration**:
  > "All data in this dashboard loads live from validated manifests and SQLite. Starting from seed 42, our procedural generator synthesized 30 source scenes across 6 topology families and 5 difficulty levels. From 1,558 valid solved candidates—with 1,258 held out strictly for balanced family quotas—we exported 300 accepted benchmark tasks spanning 11 reasoning families, with zero validation failures and 100 percent consensus across two independent deterministic solvers: NetworkX and a pure-Python solver with zero NetworkX imports."

**[0:45–1:10] Dataset Explorer & Generated Visual Question**
- **On Screen**: Switch to **Dataset Explorer**, filter by `critical_component` or `multi_hop_path`, click a task, and open image zoom modal briefly.
- **Narration**:
  > "In the Dataset Explorer, judges can search and filter across all 300 tasks by reasoning family, structural difficulty, and topology. Every image uses monochrome-safe valve, pump, and bridge-crossing symbols generated cleanly from SVG and rasterized with resvg. Notice that the model-facing export strips out scene IDs, metadata, and reference answers completely so evaluated models receive zero hidden hints."

**[1:10–1:30] Reveal Independently Verified Reference Answer**
- **On Screen**: Click **Reveal Answer** on task `ft_e508ccaa95c8e6` (or active selected task) showing `Primary Solver (networkx_primary)` vs `Secondary Solver (native_python_secondary)`.
- **Narration**:
  > "Clicking Reveal Answer displays the ground truth alongside traces from both independent solvers. For this converging topology task asking which active pump is critical to reaching tank T03, both the NetworkX solver and the independent native Python solver arrive at pump P01 deterministically—never touching an LLM to establish ground truth."

**[1:30–2:00] Counterfactual Twin Lab & Deterministic Intervention**
- **On Screen**: Open **Counterfactual Twin Lab**, view pair `ftp_60f13e6703884b` side-by-side and toggle the red visual **Diff Mask**, then switch briefly to the **Deterministic Playground** and toggle a valve.
- **Narration**:
  > "Our signature contribution is the Counterfactual Twin Engine: 100 layout-invariant pairs across 50 answer-changing edits, 20 answer-preserving semantic controls, and 30 appearance-only perturbations. Here, closing a single bypass valve changes just 0.32 percent of pixels—strictly inside the valve bounding box—and flips the verified shortest path from 5 hops to UNREACHABLE. In the Deterministic Playground, toggling any valve or pump immediately re-renders the schematic and re-solves it cleanly with both solvers."

**[2:00–2:20] Validation Laboratory & Mutation Testing**
- **On Screen**: Open **Validation Laboratory**, inspect Candidate Accounting Reconciliation, category chart, and filter the Mutation Fault Ledger.
- **Narration**:
  > "To verify our own validators, our Mutation Laboratory injects 69 controlled faults—flipped answers, broken graph edges, missing SVG symbols, double twin edits, and buggy patched solvers—alongside 10 unmodified controls. Every applicable fault was caught—57 out of 57, a 1.0000 mutation score—with zero false rejections across valid controls."

**[2:20–2:45] Model Evaluation Results & Representative Error**
- **On Screen**: Open **Model Evaluation**, highlight strict Live vs. Mock separation, select Gemini `exp_708d813ce451`, and inspect failure case `ft_2028a84ddcad62`.
- **Narration**:
  > "In Model Evaluation, live experiments stay strictly separated from mock infrastructure tests. On an authorized 5-task Stage A live smoke test, `gemini-3.5-flash-lite` completed 5 out of 5 image requests cleanly and scored 4 out of 5, failing on this level-1 bypass multi-hop task where it predicted 7 hops instead of 5. Larger Stage B ablation and Stage C twin runs have verified dry-run budgets ready whenever additional API quota is authorized."

**[2:45–3:00] Reproducibility & Closing Summary**
- **On Screen**: Open **Methodology & Docs** showing CLI reproduction commands and downloadable CSV/JSON/Markdown reports.
- **Narration**:
  > "With a single offline command—`python -m flowtrace reproduce --profile quick`—or `docker compose up --build`, anyone can regenerate scenes, tasks, counterfactual twins, and mutation reports without external API keys. Thank you for exploring FlowTrace AI."
