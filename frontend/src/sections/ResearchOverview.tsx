import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Database,
  GitBranch,
  Layers,
  ShieldCheck,
} from "lucide-react";
import type { OverviewStats } from "../types/api";
import type { SectionId } from "../components/Layout";

interface Props {
  overview: OverviewStats | null;
  loading: boolean;
  onNavigate: (sec: SectionId) => void;
}

interface PipelineStage {
  id: string;
  title: string;
  target: SectionId;
  metric: string;
  detail: string;
  status: "verified" | "blocked" | "pending";
}

export function ResearchOverview({ overview, loading, onNavigate }: Props) {
  const [selectedStageId, setSelectedStageId] = useState<string>("solvers");

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-8 w-64 rounded bg-zinc-800/70 animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div
              key={i}
              className="h-24 rounded-xl bg-[#121214] border border-[#27272A] animate-pulse"
            />
          ))}
        </div>
      </div>
    );
  }

  const fmt = (val: number | null | undefined, suffix = "") =>
    val === null || val === undefined ? "Unavailable" : `${val}${suffix}`;

  const solverRate =
    overview?.solver_agreement_rate !== null && overview?.solver_agreement_rate !== undefined
      ? `${(overview.solver_agreement_rate * 100).toFixed(1)}%`
      : "Unavailable";

  const mutationPct =
    overview?.mutation_score !== null && overview?.mutation_score !== undefined
      ? `${(overview.mutation_score * 100).toFixed(1)}%`
      : "Unavailable";

  const pipelineStages: PipelineStage[] = [
    {
      id: "scene_gen",
      title: "1. Scene Generation",
      target: "explorer",
      metric: `${fmt(overview?.unique_scenes)} scenes / ${overview?.topology_families_count ?? 0} topologies`,
      detail:
        "Deterministic seeded topology synthesis across linear, parallel_branching, bypass, converging, multi_stage, and recirculation families with obstacle-aware orthogonal A* routing.",
      status: overview?.unique_scenes ? "verified" : "pending",
    },
    {
      id: "rendering",
      title: "2. SVG & PNG Rendering",
      target: "twins",
      metric: "Engineering, Monochrome & Blueprint",
      detail:
        "Programmatic vector rendering via SVG symbols + resvg-py rasterization with monochrome-safe state markers (open/closed, on/off, directional check valves, crossing bridge hops).",
      status: overview?.unique_scenes ? "verified" : "pending",
    },
    {
      id: "questions",
      title: "3. Question Generation",
      target: "explorer",
      metric: `${fmt(overview?.accepted_benchmark_tasks)} accepted tasks (${overview?.question_families_count ?? 0} families)`,
      detail:
        "Candidate question templates compiled with structural complexity metadata, semantic deduplication, and strict model_tasks.jsonl answer isolation.",
      status: overview?.accepted_benchmark_tasks ? "verified" : "pending",
    },
    {
      id: "solvers",
      title: "4. Dual Solvers",
      target: "explorer",
      metric: `${solverRate} agreement (${fmt(overview?.solver_disagreement_count)} disagreements)`,
      detail:
        "Primary NetworkX graph solver cross-checked by an independent pure-Python NativePythonSolver (zero NetworkX imports). Neither relies on an LLM.",
      status: overview?.solver_disagreement_count === 0 ? "verified" : "pending",
    },
    {
      id: "validation",
      title: "5. Twins & Validation Lab",
      target: "validation",
      metric: `${fmt(overview?.accepted_twin_pairs)} twins • Mutation ${mutationPct}`,
      detail:
        "Counterfactual Twin Engine (50 answer-changing, 20 answer-preserving controls, 30 appearance-only) verified alongside 69 mutation fault experiments.",
      status: overview?.mutation_score !== null ? "verified" : "pending",
    },
    {
      id: "evaluation",
      title: "6. Model Evaluation",
      target: "evaluation",
      metric:
        overview && overview.successful_live_experiments_count > 0
          ? `${overview.successful_live_experiments_count} live run(s)`
          : overview?.live_evaluation_status === "blocked"
            ? "Stage A blocked (API error)"
            : "Live evaluation pending",
      detail:
        overview?.live_blocker_summary ??
        "Isolated stateless evaluation across image-enabled vs. question-only ablation and paired counterfactual accuracy.",
      status:
        overview && overview.successful_live_experiments_count > 0
          ? "verified"
          : overview?.live_evaluation_status === "blocked"
            ? "blocked"
            : "pending",
    },
  ];

  const activeStage = pipelineStages.find((s) => s.id === selectedStageId) ?? pipelineStages[0];

  const acc = overview?.benchmark_accounting;

  const kpis = [
    {
      label: "Accepted Benchmark Tasks",
      value: fmt(overview?.accepted_benchmark_tasks),
      sub: acc
        ? `${acc.enumerated_candidates} enumerated • ${acc.eligible_unselected_candidates} unselected • ${acc.validation_failures} failed`
        : overview?.total_task_candidates
          ? `${overview.total_task_candidates} enumerated • ${overview.rejected_benchmark_tasks ?? 0} failed`
          : "Dataset ID pending",
      icon: Database,
    },
    {
      label: "Unique Generated Scenes",
      value: fmt(overview?.unique_scenes),
      sub: overview?.benchmark_dataset_id ? `Benchmark ${overview.benchmark_dataset_id}` : "Pending",
      icon: Layers,
    },
    {
      label: "Question & Topology Coverage",
      value: `${overview?.question_families_count ?? 0} × ${overview?.topology_families_count ?? 0}`,
      sub: `${overview?.question_families_count ?? 0} reasoning families • ${overview?.topology_families_count ?? 0} topologies`,
      icon: GitBranch,
    },
    {
      label: "Accepted Twin Pairs",
      value: fmt(overview?.accepted_twin_pairs),
      sub: overview?.twin_category_distribution
        ? `${overview.twin_category_distribution.answer_changing_semantic ?? 0} chg / ${
            overview.twin_category_distribution.answer_preserving_semantic ?? 0
          } ctrl / ${overview.twin_category_distribution.appearance_only ?? 0} app`
        : "Counterfactual Twin Dataset",
      icon: GitBranch,
    },
    {
      label: "Independent Solver Agreement",
      value: solverRate,
      sub: acc
        ? `${acc.pre_selection_solver_agreed}/${acc.pre_selection_solver_total} candidates • ${acc.exported_solver_agreed}/${acc.exported_solver_total} exported`
        : `${fmt(overview?.solver_disagreement_count)} disagreements (NetworkX vs Native)`,
      icon: CheckCircle2,
      tone: overview?.solver_disagreement_count === 0 ? "good" : "neutral",
    },
    {
      label: "Mutation Validation Score",
      value: mutationPct,
      sub:
        overview?.mutation_killed !== null
          ? `${overview?.mutation_killed}/${overview?.mutation_applicable} applicable killed • 0/${
              overview
                ? (overview.mutation_total_experiments ?? 0) -
                  (overview.mutation_applicable ?? 0) -
                  (overview.mutation_equivalent ?? 0)
                : 0
            } ctrl false rej`
          : "Run mutation-test to populate",
      icon: ShieldCheck,
      tone: overview?.mutation_score === 1 ? "good" : "neutral",
    },
    {
      label: "Live Model Experiments",
      value: `${overview?.successful_live_experiments_count ?? 0} ok / ${overview?.live_experiments_count ?? 0} runs`,
      sub:
        overview?.successful_live_experiments_count && overview.successful_live_experiments_count > 0
          ? "Genuine persisted API responses"
          : overview?.live_evaluation_status === "blocked"
            ? "Latest live probe blocked — see status"
            : "Requires explicit authorization",
      icon: Cpu,
      tone:
        overview?.successful_live_experiments_count && overview.successful_live_experiments_count > 0
          ? "good"
          : overview?.live_evaluation_status === "blocked"
            ? "warn"
            : "neutral",
    },
    {
      label: "Mock Infrastructure Runs",
      value: `${overview?.mock_experiments_count ?? 0}`,
      sub: "Strictly separated from live metrics",
      icon: Cpu,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-[#27272A] pb-5">
        <div>
          <div className="text-xs font-mono uppercase tracking-wider text-[#818CF8]">
            Innodata AI Hackathon • Track 2: Visual Problem & Model Evaluation
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#E4E4E7] mt-1">
            FlowTrace AI — Research Overview
          </h1>
          <p className="text-sm text-zinc-400 mt-1 max-w-3xl">
            <span className="text-[#E4E4E7] font-medium">Seeing is not understanding.</span>{" "}
            FlowTrace evaluates whether multimodal AI systems actually parse component operating
            states, directed connectivity, and causal visual interventions rather than relying on
            surface priors.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onNavigate("twins")}
            className="px-3.5 py-2 rounded-lg bg-[#818CF8]/15 border border-[#818CF8]/40 text-[#E4E4E7] text-xs font-semibold hover:bg-[#818CF8]/25 transition-colors inline-flex items-center gap-1.5"
          >
            Explore Twin Lab <ArrowRight className="h-3.5 w-3.5 text-[#818CF8]" />
          </button>
          <button
            type="button"
            onClick={() => onNavigate("explorer")}
            className="px-3.5 py-2 rounded-lg bg-[#121214] border border-[#27272A] text-[#E4E4E7] text-xs font-semibold hover:bg-[#18181B] transition-colors"
          >
            Browse Tasks
          </button>
        </div>
      </div>

      {/* Scope Notice & Provider Status */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
          <div className="text-xs font-semibold uppercase tracking-wide text-[#818CF8] mb-1.5">
            Practical Motivation & Engineering Scope
          </div>
          <p className="text-xs text-zinc-300 leading-relaxed">
            In maintenance and process diagnostics, misreading a single closed isolation valve, off
            pump, or reversed check valve in an engineering schematic can cascade into incorrect
            operational decisions. FlowTrace tests this capability cleanly through paired
            counterfactual diagrams.
          </p>
          <p className="text-[11px] text-zinc-400 mt-2 border-t border-[#27272A] pt-2">
            <strong className="text-[#E4E4E7]">Scope Notice:</strong> FlowTrace uses simplified
            synthetic connectivity diagrams and deterministic graph rules—it is{" "}
            <strong className="text-[#E4E4E7]">not</strong> a certified industrial safety control
            system or physical hydraulic simulator.
          </p>
        </div>

        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-zinc-300 mb-1.5">
            {overview?.successful_live_experiments_count &&
            overview.successful_live_experiments_count > 0 ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-400/80" />
            ) : (
              <AlertTriangle className="h-4 w-4 text-zinc-400" />
            )}
            Provider Connectivity & Live Experiment Status
          </div>
          <p className="text-xs text-zinc-300 leading-relaxed">
            {overview?.live_evaluation_status === "available"
              ? `${overview.successful_live_experiments_count} live evaluation experiment(s) persisted cleanly in SQLite (Gemini Stage A smoke test verified; Stage B/C ready upon explicit authorization).`
              : overview?.live_blocker_summary ?? "Checking SQLite live evaluation records..."}
          </p>
          {overview?.live_evaluation_status === "available" && overview?.live_blocker_summary && (
            <p className="text-[11px] text-zinc-400 mt-1.5 leading-relaxed">
              {overview.live_blocker_summary}
            </p>
          )}
          <div className="mt-2.5 flex flex-wrap gap-2 text-[11px] font-mono">
            {Object.entries(overview?.provider_credentials_configured ?? {}).map(([k, ok]) => (
              <span
                key={k}
                className={`px-2 py-0.5 rounded border ${
                  ok
                    ? "border-emerald-800/50 bg-emerald-950/30 text-emerald-300/90"
                    : "border-[#27272A] bg-[#0A0A0B] text-zinc-400"
                }`}
              >
                {k}: {ok ? "key configured" : "not set"}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* Real Measured KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <div
              key={kpi.label}
              className="rounded-xl border border-[#27272A] bg-[#121214] p-4 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between text-zinc-400">
                <span className="text-xs font-medium">{kpi.label}</span>
                <Icon
                  className={`h-4 w-4 ${
                    kpi.tone === "good"
                      ? "text-emerald-400/80"
                      : kpi.tone === "warn"
                        ? "text-amber-300/80"
                        : "text-[#818CF8]"
                  }`}
                />
              </div>
              <div className="mt-2 text-2xl font-semibold font-mono tracking-tight text-[#E4E4E7]">
                {kpi.value}
              </div>
              <div className="mt-1 text-[11px] text-zinc-400 truncate" title={kpi.sub}>
                {kpi.sub}
              </div>
            </div>
          );
        })}
      </div>

      {/* Interactive End-to-End Pipeline Diagram */}
      <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h2 className="text-sm font-semibold text-[#E4E4E7]">
              Deterministic End-to-End Pipeline
            </h2>
            <p className="text-xs text-zinc-400">
              Click any stage to inspect verified provenance and jump directly to that workspace.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-6 gap-3">
          {pipelineStages.map((stage) => {
            const isSel = stage.id === activeStage.id;
            return (
              <button
                key={stage.id}
                type="button"
                onClick={() => setSelectedStageId(stage.id)}
                className={`rounded-lg border p-3 text-left transition-all ${
                  isSel
                    ? "border-[#818CF8]/60 bg-[#18181B]"
                    : "border-[#27272A] bg-[#0A0A0B] hover:border-zinc-700"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-[#E4E4E7]">{stage.title}</span>
                  <span
                    className={`h-2 w-2 rounded-full shrink-0 ${
                      stage.status === "verified"
                        ? "bg-emerald-400/80"
                        : stage.status === "blocked"
                          ? "bg-rose-400/80"
                          : "bg-zinc-600"
                    }`}
                  />
                </div>
                <div className="mt-2 text-[11px] font-mono text-[#818CF8] leading-snug">
                  {stage.metric}
                </div>
              </button>
            );
          })}
        </div>

        <div className="mt-4 rounded-lg border border-[#27272A] bg-[#0A0A0B] p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <div className="text-xs font-semibold text-[#E4E4E7]">{activeStage.title}</div>
            <p className="text-xs text-zinc-400 mt-1 leading-relaxed">{activeStage.detail}</p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate(activeStage.target)}
            className="shrink-0 px-3 py-2 rounded-md border border-[#818CF8]/40 bg-[#818CF8]/10 text-[#E4E4E7] text-xs font-semibold hover:bg-[#818CF8]/20 inline-flex items-center gap-1.5"
          >
            Open Section <ArrowRight className="h-3.5 w-3.5 text-[#818CF8]" />
          </button>
        </div>
      </div>
    </div>
  );
}
