import { useEffect, useState } from "react";
import {
  BarChart,
  Bar,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  FileWarning,
  FlaskConical,
} from "lucide-react";
import { api, formatAnswer, formatRatioPct } from "../api/client";
import type {
  ExperimentAnalyticsReport,
  ExperimentRecord,
  MetricRatio,
  OverviewStats,
} from "../types/api";
import { ImageModal } from "../components/ImageModal";

interface Props {
  overview: OverviewStats | null;
  experiments: ExperimentRecord[];
}

function ratioPctValue(r: MetricRatio | undefined | null): number | null {
  if (!r || r.value === null || r.denominator === 0) return null;
  return Number((r.value * 100).toFixed(1));
}

function summarizeProviderError(raw: string | null | undefined): string {
  if (!raw) return "API request failed";
  if (raw.includes("403") || raw.includes("PermissionDenied")) {
    return "Access denied (HTTP 403): API token lacks model entitlement";
  }
  if (raw.includes("404") || raw.includes("NOT_FOUND")) {
    return "Model not found or retired (HTTP 404)";
  }
  if (raw.includes("401") || raw.includes("AuthenticationError")) {
    return "Authentication error (HTTP 401): verify API key";
  }
  if (raw.includes("429") || raw.includes("RateLimit")) {
    return "Rate limited (HTTP 429)";
  }
  if (raw.toLowerCase().includes("timeout") || raw.toLowerCase().includes("timed out")) {
    return "Request timed out";
  }
  return raw.split("\n")[0].slice(0, 96);
}

export function ModelEvaluation({ overview, experiments }: Props) {
  const liveExps = experiments.filter((e) => e.execution_kind === "live");
  const mockExps = experiments.filter((e) => e.execution_kind === "mock");
  const firstSuccessfulLive = liveExps.find((e) => e.requests_succeeded > 0);

  const [selectedExpId, setSelectedExpId] = useState<string>(
    firstSuccessfulLive?.experiment_id ??
      liveExps[0]?.experiment_id ??
      mockExps[0]?.experiment_id ??
      "",
  );
  const [analytics, setAnalytics] = useState<ExperimentAnalyticsReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [zoomSrc, setZoomSrc] = useState<{ src: string; title: string } | null>(null);

  useEffect(() => {
    if (!selectedExpId && experiments.length > 0) {
      setSelectedExpId(
        firstSuccessfulLive?.experiment_id ??
          liveExps[0]?.experiment_id ??
          mockExps[0]?.experiment_id ??
          "",
      );
    }
  }, [experiments.length]);

  useEffect(() => {
    if (!selectedExpId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getExperimentMetrics(selectedExpId)
      .then((res) => {
        if (!cancelled) setAnalytics(res);
      })
      .catch((err) => {
        if (!cancelled) setError(String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedExpId]);

  const exp = analytics?.experiment;
  const imgMode = analytics?.mode_summaries.image;
  const txtMode = analytics?.mode_summaries.question_only;
  const primaryMode = imgMode ?? txtMode;
  const ablation = analytics?.ablation;
  const cf = analytics?.counterfactual;

  const groundingChartData =
    imgMode || txtMode
      ? [
          ...(imgMode
            ? [
                {
                  name: "Image-Enabled",
                  accuracy: ratioPctValue(imgMode.valid_accuracy),
                  endToEnd: ratioPctValue(imgMode.end_to_end_accuracy),
                },
              ]
            : []),
          ...(txtMode
            ? [
                {
                  name: "Question-Only",
                  accuracy: ratioPctValue(txtMode.valid_accuracy),
                  endToEnd: ratioPctValue(txtMode.end_to_end_accuracy),
                },
              ]
            : []),
        ]
      : [];

  const hasGroundingValues = groundingChartData.some(
    (d) => d.accuracy !== null || d.endToEnd !== null,
  );

  const familyChartData = analytics
    ? Object.entries(analytics.by_question_family).map(([fam, modes]) => ({
        family: fam.replace(/_/g, " "),
        imagePct: ratioPctValue(modes.image),
      }))
    : [];
  const hasFamilyValues = familyChartData.some((d) => d.imagePct !== null);

  const difficultyChartData = analytics
    ? Object.entries(analytics.by_difficulty).map(([diff, modes]) => ({
        difficulty: diff,
        imagePct: ratioPctValue(modes.image),
      }))
    : [];
  const hasDifficultyValues = difficultyChartData.some((d) => d.imagePct !== null);

  const cfChartData = cf
    ? [
        {
          metric: "Baseline Orig",
          pct: ratioPctValue(cf.pair_metrics.baseline_accuracy),
        },
        {
          metric: "Semantic Twin",
          pct: ratioPctValue(cf.pair_metrics.semantic_twin_accuracy),
        },
        {
          metric: "Joint Pair",
          pct: ratioPctValue(cf.pair_metrics.joint_pair_accuracy),
        },
        {
          metric: "Control Twin",
          pct: ratioPctValue(cf.answer_preserving_control_accuracy),
        },
        {
          metric: "Appearance Rob",
          pct: ratioPctValue(cf.pair_metrics.appearance_robustness),
        },
      ]
    : [];
  const hasCfValues = cfChartData.some((d) => d.pct !== null);

  const failureChartData = analytics
    ? Object.entries(analytics.failure_counts).map(([cat, count]) => ({
        category: cat.replace(/_/g, " "),
        count,
      }))
    : [];

  const efficiencyData = analytics
    ? Object.entries(analytics.mode_summaries).map(([m, s]) => ({
        mode: m,
        meanMs: s.mean_latency_ms,
        medianMs: s.median_latency_ms,
        inTokens: s.total_input_tokens,
        outTokens: s.total_output_tokens,
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-[#27272A] pb-4">
        <div>
          <h1 className="text-xl font-semibold text-[#E4E4E7]">
            Model Evaluation & Research Analytics
          </h1>
          <p className="text-xs text-zinc-400 mt-1">
            Inspect persisted SQLite evaluation runs, ablation comparisons, counterfactual metrics,
            and deterministic failure fingerprints. Live rankings strictly exclude mock tests.
          </p>
        </div>

        {exp && (
          <div className="flex flex-wrap gap-2">
            <a
              href={`/api/reports/${encodeURIComponent(exp.experiment_id)}/download/experiment_summary.json`}
              className="px-3 py-1.5 rounded-md border border-[#27272A] bg-[#121214] text-xs text-[#E4E4E7] hover:bg-[#18181B] inline-flex items-center gap-1.5"
            >
              <Download className="h-3.5 w-3.5 text-[#818CF8]" /> JSON Summary
            </a>
            <a
              href={`/api/reports/${encodeURIComponent(exp.experiment_id)}/download/task_results.csv`}
              className="px-3 py-1.5 rounded-md border border-[#27272A] bg-[#121214] text-xs text-[#E4E4E7] hover:bg-[#18181B] inline-flex items-center gap-1.5"
            >
              <Download className="h-3.5 w-3.5 text-[#818CF8]" /> CSV Results
            </a>
          </div>
        )}
      </div>

      {/* Live Connectivity / Blocker Banner */}
      <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
        <div className="flex items-start gap-3">
          {overview && overview.successful_live_experiments_count > 0 ? (
            <CheckCircle2 className="h-5 w-5 text-emerald-400/80 shrink-0 mt-0.5" />
          ) : (
            <AlertTriangle className="h-5 w-5 text-zinc-400 shrink-0 mt-0.5" />
          )}
          <div className="space-y-1 text-xs">
            <div className="font-semibold text-[#E4E4E7]">
              {overview && overview.successful_live_experiments_count > 0
                ? "Live Frontier Model Runs Persisted in SQLite"
                : "Live Frontier Model Evaluation Currently Pending / Blocked"}
            </div>
            <p className="text-zinc-300 leading-relaxed">
              {overview && overview.successful_live_experiments_count > 0
                ? `${overview.successful_live_experiments_count} live evaluation experiment(s) persisted in SQLite (${liveExps
                    .filter((e) => e.requests_succeeded > 0)
                    .map((e) => `${e.provider}/${e.requested_model} n=${e.requests_succeeded}`)
                    .join(", ")}). ${overview.live_blocker_summary ?? ""}`
                : overview?.live_blocker_summary ??
                  "No live evaluation has completed successfully yet."}{" "}
              FlowTrace never substitutes mock runs for live frontier accuracy.
            </p>
          </div>
        </div>
      </div>

      {/* Live vs Mock Selector */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#818CF8] inline-flex items-center gap-1.5">
              <Cpu className="h-3.5 w-3.5" /> Live Experiments ({liveExps.length})
            </span>
            <span className="text-[10px] font-mono text-zinc-400">Production / Smoke Runs</span>
          </div>
          {liveExps.length === 0 ? (
            <div className="text-xs text-zinc-400 py-2">No live experiments recorded.</div>
          ) : (
            <div className="space-y-1.5">
              {liveExps.map((e) => (
                <button
                  key={e.experiment_id}
                  type="button"
                  onClick={() => setSelectedExpId(e.experiment_id)}
                  className={`w-full text-left px-3 py-2 rounded-lg border text-xs flex items-center justify-between ${
                    selectedExpId === e.experiment_id
                      ? "border-[#818CF8]/50 bg-[#18181B]"
                      : "border-[#27272A] bg-[#0A0A0B] hover:border-zinc-700"
                  }`}
                >
                  <div>
                    <span className="font-mono text-[#E4E4E7]">{e.requested_model}</span>{" "}
                    <span className="text-zinc-400 font-mono">
                      ({e.provider} • {e.experiment_id})
                    </span>
                  </div>
                  <span
                    className={`font-mono text-[11px] px-1.5 py-0.5 rounded border ${
                      e.requests_succeeded > 0
                        ? "border-emerald-800/40 bg-emerald-950/30 text-emerald-300/90"
                        : "border-rose-800/40 bg-rose-950/30 text-rose-300/90"
                    }`}
                  >
                    {e.requests_succeeded}/{e.requests_attempted} ok
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-zinc-300 inline-flex items-center gap-1.5">
              <FlaskConical className="h-3.5 w-3.5 text-zinc-400" /> Infrastructure Mock Runs (
              {mockExps.length})
            </span>
            <span className="text-[10px] font-mono text-zinc-400">
              MOCK — Never Frontier Rankings
            </span>
          </div>
          {mockExps.length === 0 ? (
            <div className="text-xs text-zinc-400 py-2">No mock runs recorded.</div>
          ) : (
            <div className="space-y-1.5">
              {mockExps.map((e) => (
                <button
                  key={e.experiment_id}
                  type="button"
                  onClick={() => setSelectedExpId(e.experiment_id)}
                  className={`w-full text-left px-3 py-2 rounded-lg border text-xs flex items-center justify-between ${
                    selectedExpId === e.experiment_id
                      ? "border-[#818CF8]/50 bg-[#18181B]"
                      : "border-[#27272A] bg-[#0A0A0B] hover:border-zinc-700"
                  }`}
                >
                  <div>
                    <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#18181B] border border-[#27272A] text-zinc-400 mr-2">
                      MOCK
                    </span>
                    <span className="font-mono text-[#E4E4E7]">{e.requested_model}</span>{" "}
                    <span className="text-zinc-400 font-mono">({e.dataset_kind})</span>
                  </div>
                  <span className="font-mono text-[11px] text-zinc-300">
                    {e.requests_succeeded}/{e.requests_attempted} ok
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-900/50 bg-rose-950/20 p-3 text-xs text-rose-200/90">
          {error}
        </div>
      )}

      {loading && (
        <div className="p-8 text-center text-xs text-zinc-400">Loading analytics...</div>
      )}

      {analytics && exp && (
        <div className="space-y-6">
          <div className="rounded-lg border border-[#27272A] bg-[#121214] px-4 py-2.5 text-xs flex flex-wrap items-center justify-between gap-2 text-zinc-300">
            <div>
              {exp.execution_kind === "mock" ? (
                <span>
                  <strong className="text-[#E4E4E7]">
                    INFRASTRUCTURE MOCK RUN ({exp.experiment_id})
                  </strong>{" "}
                  — Deterministic placeholder outputs verifying scoring, charts, and SQLite
                  schema only. Not evidence of AI model capability.
                </span>
              ) : (
                <span>
                  <strong className="text-[#818CF8]">
                    LIVE EXPERIMENT ({exp.experiment_id}, {exp.provider} / {exp.requested_model})
                  </strong>{" "}
                  — Sample size n={analytics.sampling_config.selected_task_ids.length} (Stage A
                  smoke test; do not extrapolate broad conclusions from small n).
                </span>
              )}
            </div>
            <span className="font-mono text-[11px] text-zinc-400">
              Prompt {exp.prompt_version} ({exp.prompt_hash}) • Seed {exp.sampling_seed}
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
            {[
              {
                label: "Valid Accuracy",
                val: primaryMode ? formatRatioPct(primaryMode.valid_accuracy) : "Not evaluated",
              },
              {
                label: "End-to-End Accuracy",
                val: primaryMode
                  ? formatRatioPct(primaryMode.end_to_end_accuracy)
                  : "Not evaluated",
              },
              {
                label: "Image-Enabled Acc",
                val: imgMode ? formatRatioPct(imgMode.valid_accuracy) : "Not evaluated",
              },
              {
                label: "Question-Only Acc",
                val: txtMode ? formatRatioPct(txtMode.valid_accuracy) : "Not evaluated",
              },
              {
                label: "Visual Grounding Gain",
                val:
                  ablation && ablation.visual_grounding_gain_pp !== null
                    ? `${ablation.visual_grounding_gain_pp >= 0 ? "+" : ""}${ablation.visual_grounding_gain_pp} pp`
                    : "Not evaluated",
              },
              {
                label: "Joint Pair Accuracy",
                val: cf ? formatRatioPct(cf.pair_metrics.joint_pair_accuracy) : "Not evaluated",
              },
              {
                label: "Cond Counterfactual",
                val: cf
                  ? formatRatioPct(cf.pair_metrics.conditional_counterfactual_accuracy)
                  : "Not evaluated",
              },
              {
                label: "Appearance Robustness",
                val: cf ? formatRatioPct(cf.pair_metrics.appearance_robustness) : "Not evaluated",
              },
              {
                label: "Control Consistency",
                val: cf
                  ? formatRatioPct(cf.pair_metrics.answer_preserving_consistency)
                  : "Not evaluated",
              },
              {
                label: "API Fail / Invalid",
                val: primaryMode
                  ? `${((primaryMode.api_failure_rate.value ?? 0) * 100).toFixed(0)}% / ${(
                      (primaryMode.invalid_response_rate.value ?? 0) * 100
                    ).toFixed(0)}%`
                  : "Not evaluated",
              },
            ].map((c) => (
              <div
                key={c.label}
                className="rounded-lg border border-[#27272A] bg-[#121214] p-3"
              >
                <div className="text-[11px] text-zinc-400">{c.label}</div>
                <div className="text-sm font-mono font-semibold text-[#E4E4E7] mt-1">{c.val}</div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
              <h3 className="text-xs font-semibold text-[#E4E4E7] mb-3">
                A. Visual Grounding Comparison (Image vs. Question-Only)
              </h3>
              {!hasGroundingValues ? (
                <div className="h-56 flex items-center justify-center text-xs text-zinc-500">
                  Not evaluated (no completed valid predictions)
                </div>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={groundingChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272A" />
                      <XAxis dataKey="name" tick={{ fill: "#A1A1AA", fontSize: 11 }} />
                      <YAxis domain={[0, 100]} tick={{ fill: "#A1A1AA", fontSize: 11 }} unit="%" />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#121214",
                          borderColor: "#27272A",
                          color: "#E4E4E7",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="accuracy" name="Valid Accuracy %" fill="#818CF8" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="endToEnd" name="End-to-End %" fill="#E4E4E7" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
              <h3 className="text-xs font-semibold text-[#E4E4E7] mb-3">
                B. Question Family Accuracy (%)
              </h3>
              {!hasFamilyValues ? (
                <div className="h-56 flex items-center justify-center text-xs text-zinc-500">
                  Not evaluated (no completed valid image predictions)
                </div>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={familyChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272A" />
                      <XAxis
                        dataKey="family"
                        tick={{ fill: "#A1A1AA", fontSize: 10 }}
                        interval={0}
                        angle={-18}
                        textAnchor="end"
                        height={54}
                      />
                      <YAxis domain={[0, 100]} tick={{ fill: "#A1A1AA", fontSize: 11 }} unit="%" />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#121214",
                          borderColor: "#27272A",
                          color: "#E4E4E7",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="imagePct" name="Image Acc %" fill="#818CF8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
              <h3 className="text-xs font-semibold text-[#E4E4E7] mb-3">
                C. Accuracy by Structural Difficulty Level (L1–L5)
              </h3>
              {!hasDifficultyValues ? (
                <div className="h-56 flex items-center justify-center text-xs text-zinc-500">
                  Not evaluated (no completed valid image predictions)
                </div>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={difficultyChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272A" />
                      <XAxis dataKey="difficulty" tick={{ fill: "#A1A1AA", fontSize: 11 }} />
                      <YAxis domain={[0, 100]} tick={{ fill: "#A1A1AA", fontSize: 11 }} unit="%" />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#121214",
                          borderColor: "#27272A",
                          color: "#E4E4E7",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="imagePct" name="Image Acc %" fill="#E4E4E7" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
              <h3 className="text-xs font-semibold text-[#E4E4E7] mb-3">
                D. Counterfactual Twin Metrics (%)
              </h3>
              {!hasCfValues ? (
                <div className="h-56 flex items-center justify-center text-xs text-zinc-500">
                  Not evaluated on twin dataset (select a twin experiment above).
                </div>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={cfChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272A" />
                      <XAxis dataKey="metric" tick={{ fill: "#A1A1AA", fontSize: 11 }} />
                      <YAxis domain={[0, 100]} tick={{ fill: "#A1A1AA", fontSize: 11 }} unit="%" />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#121214",
                          borderColor: "#27272A",
                          color: "#E4E4E7",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="pct" name="Rate %" fill="#818CF8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4">
              <h3 className="text-xs font-semibold text-[#E4E4E7] mb-3">
                E. Deterministic Failure Fingerprint Counts
              </h3>
              {failureChartData.length === 0 ? (
                <div className="h-56 flex items-center justify-center text-xs text-zinc-500">
                  Zero failures recorded.
                </div>
              ) : (
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={failureChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#27272A" />
                      <XAxis
                        dataKey="category"
                        tick={{ fill: "#A1A1AA", fontSize: 10 }}
                        interval={0}
                        angle={-18}
                        textAnchor="end"
                        height={54}
                      />
                      <YAxis allowDecimals={false} tick={{ fill: "#A1A1AA", fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#121214",
                          borderColor: "#27272A",
                          color: "#E4E4E7",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="count" name="Failures" fill="#FB7185" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4 space-y-3">
              <h3 className="text-xs font-semibold text-[#E4E4E7]">
                F. Efficiency Analysis (Latency, Tokens & Cost)
              </h3>
              <div className="space-y-2 text-xs font-mono">
                {efficiencyData.map((row) => (
                  <div
                    key={row.mode}
                    className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3 flex flex-wrap items-center justify-between gap-2"
                  >
                    <span className="text-[#818CF8] font-semibold">{row.mode}</span>
                    <span className="text-zinc-300">
                      Mean: {row.meanMs !== null ? `${row.meanMs.toFixed(1)}ms` : "unavailable"} | Median:{" "}
                      {row.medianMs !== null ? `${row.medianMs.toFixed(1)}ms` : "unavailable"}
                    </span>
                    <span className="text-zinc-400">
                      Tokens in/out: {row.inTokens ?? "—"} / {row.outTokens ?? "—"} | Cost:{" "}
                      {exp.estimated_cost_usd !== null ? `$${exp.estimated_cost_usd}` : "unknown"}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-sm font-semibold text-[#E4E4E7] inline-flex items-center gap-2">
                  <FileWarning className="h-4 w-4 text-rose-400/80" />
                  Failure Case Explorer ({analytics.representative_failures.length} representative)
                </h3>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Actual persisted diagrams, questions, verified answers, and observed outputs
                  (classified strictly from response metadata without inventing hidden CoT).
                </p>
              </div>
            </div>

            {analytics.representative_failures.length === 0 ? (
              <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-6 text-center text-xs text-zinc-400 inline-flex w-full justify-center items-center gap-2">
                <AlertCircle className="h-4 w-4 text-zinc-500" />
                No failure cases recorded for this experiment.
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {analytics.representative_failures.slice(0, 8).map((fc, idx) => {
                  const imgUrl = `/api/datasets/${encodeURIComponent(exp.dataset_id)}/files/${fc.image_path}`;
                  return (
                    <div
                      key={`${fc.task_id}-${fc.evaluation_mode}-${idx}`}
                      className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3.5 space-y-2.5"
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px] font-mono">
                        <span className="text-[#818CF8]">
                          {fc.task_id} ({fc.evaluation_mode})
                        </span>
                        <span className="px-2 py-0.5 rounded bg-rose-950/40 border border-rose-800/40 text-rose-300/90">
                          {fc.failure_category}
                        </span>
                      </div>
                      <img
                        src={imgUrl}
                        alt={fc.task_id}
                        loading="lazy"
                        className="w-full h-36 object-contain rounded bg-white border border-[#27272A] cursor-zoom-in"
                        onClick={() =>
                          setZoomSrc({
                            src: imgUrl,
                            title: `Failure ${fc.task_id} (${fc.failure_category})`,
                          })
                        }
                      />
                      <div className="text-xs text-[#E4E4E7]">{fc.question}</div>
                      <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
                        <div className="p-2 rounded bg-[#121214] border border-[#27272A]">
                          <div className="text-zinc-400">Reference</div>
                          <div className="text-emerald-300/90 mt-0.5">
                            {formatAnswer(fc.reference_answer)}
                          </div>
                        </div>
                        <div className="p-2 rounded bg-[#121214] border border-[#27272A]">
                          <div className="text-zinc-400">Observed Output</div>
                          {fc.status === "api_failure" ? (
                            <div className="text-rose-300/90 mt-0.5 space-y-1">
                              <div>{summarizeProviderError(fc.error_reason)}</div>
                              {fc.error_reason && (
                                <details className="text-[10px] text-zinc-400">
                                  <summary className="cursor-pointer hover:text-zinc-300">
                                    Technical details
                                  </summary>
                                  <div className="mt-1 whitespace-pre-wrap break-all bg-[#0A0A0B] p-1.5 rounded border border-[#27272A]">
                                    {fc.error_reason}
                                  </div>
                                </details>
                              )}
                            </div>
                          ) : (
                            <div className="text-rose-300/90 mt-0.5 truncate">
                              {formatAnswer(fc.parsed_answer ?? fc.raw_response)}
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}

      <ImageModal
        src={zoomSrc?.src ?? null}
        title={zoomSrc?.title ?? ""}
        onClose={() => setZoomSrc(null)}
      />
    </div>
  );
}
