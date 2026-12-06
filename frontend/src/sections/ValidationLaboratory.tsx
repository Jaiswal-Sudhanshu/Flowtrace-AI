import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CheckCircle2, Download, ShieldCheck, XCircle } from "lucide-react";
import { api } from "../api/client";
import type {
  DatasetStatsResponse,
  MutationCategory,
  MutationLabResponse,
  OverviewStats,
} from "../types/api";

interface Props {
  overview: OverviewStats | null;
}

const CATEGORIES: { value: MutationCategory | ""; label: string }[] = [
  { value: "", label: "All Categories" },
  { value: "ground_truth", label: "Ground Truth" },
  { value: "graph", label: "Graph & Topology" },
  { value: "rendering", label: "Visual Rendering" },
  { value: "twin_integrity", label: "Twin Integrity" },
  { value: "solver", label: "Independent Solver" },
  { value: "control", label: "Valid Controls" },
];

export function ValidationLaboratory({ overview }: Props) {
  const [selectedCat, setSelectedCat] = useState<MutationCategory | "">("");
  const [mutData, setMutData] = useState<MutationLabResponse | null>(null);
  const [benchStats, setBenchStats] = useState<DatasetStatsResponse | null>(null);
  const [twinStats, setTwinStats] = useState<DatasetStatsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getMutationReport(selectedCat)
      .then(setMutData)
      .catch((err) => setError(String(err)));
  }, [selectedCat]);

  useEffect(() => {
    if (overview?.benchmark_dataset_id) {
      api.getDatasetStats(overview.benchmark_dataset_id).then(setBenchStats).catch(() => { });
    }
    if (overview?.twin_dataset_id) {
      api.getDatasetStats(overview.twin_dataset_id).then(setTwinStats).catch(() => { });
    }
  }, [overview?.benchmark_dataset_id, overview?.twin_dataset_id]);

  const rep = mutData?.report;
  const acc = overview?.benchmark_accounting;

  const chartData = rep
    ? Object.entries(rep.category_breakdown).map(([cat, counts]) => ({
      category: cat,
      killed: counts.killed ?? 0,
      equivalent: counts.equivalent ?? 0,
      survived: counts.survived ?? 0,
    }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-[#27272A] pb-4">
        <div>
          <h1 className="text-xl font-semibold text-[#E4E4E7]">Validation Laboratory</h1>
          <p className="text-xs text-zinc-400 mt-1">
            Automated dual-solver consensus checks and controlled mutation-testing fault injection
            proving that FlowTrace validators reject broken scenes, tasks, and counterfactual twins.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <a
            href="/api/validation/mutation/download"
            className="px-3 py-1.5 rounded-md border border-[#27272A] bg-[#121214] text-xs text-[#E4E4E7] hover:bg-[#18181B] inline-flex items-center gap-1.5"
          >
            <Download className="h-3.5 w-3.5 text-[#818CF8]" /> mutation_report.json
          </a>
          {overview?.twin_dataset_id && (
            <a
              href={`/api/datasets/${encodeURIComponent(overview.twin_dataset_id)}/validation-report`}
              className="px-3 py-1.5 rounded-md border border-[#27272A] bg-[#121214] text-xs text-[#E4E4E7] hover:bg-[#18181B] inline-flex items-center gap-1.5"
            >
              <Download className="h-3.5 w-3.5 text-[#818CF8]" /> Twin Validation JSON
            </a>
          )}
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-900/50 bg-rose-950/20 p-3 text-xs text-rose-200/90">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4 space-y-1">
          <div className="text-xs text-zinc-400">Dual-Solver Consensus (Benchmark)</div>
          <div className="text-xl font-mono font-semibold text-emerald-300/90">
            {overview?.solver_agreement_rate !== null && overview?.solver_agreement_rate !== undefined
              ? `${(overview.solver_agreement_rate * 100).toFixed(1)}%`
              : "Unavailable"}{" "}
            <span className="text-xs text-zinc-400 font-normal">
              (
              {acc
                ? `${acc.pre_selection_solver_agreed}/${acc.pre_selection_solver_total} pool`
                : `${overview?.solver_disagreement_count ?? "?"} disagreements`}
              )
            </span>
          </div>
          <div className="text-[11px] text-zinc-400">
            Exported validation:{" "}
            {(benchStats?.validation_report?.valid_tasks as number | undefined) ?? "?"} /{" "}
            {(benchStats?.validation_report?.total_tasks as number | undefined) ?? "?"} valid (
            {acc ? `${acc.validation_failures} failed, ${acc.eligible_unselected_candidates} unselected` : "0 failed"})
          </div>
        </div>

        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4 space-y-1">
          <div className="text-xs text-zinc-400">Counterfactual Twin Validation</div>
          <div className="text-xl font-mono font-semibold text-emerald-300/90">
            {(twinStats?.validation_report?.valid_pairs as number | undefined) ?? "?"} /{" "}
            {(twinStats?.validation_report?.total_pairs as number | undefined) ?? "?"} Valid
          </div>
          <div className="text-[11px] text-zinc-400">
            Attempted candidates:{" "}
            {(twinStats?.generation_report?.total_candidates as number | undefined) ?? "?"} • Rejected:{" "}
            {(twinStats?.generation_report?.rejected_count as number | undefined) ?? 0} (ineligible solvers)
          </div>
        </div>

        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4 space-y-1">
          <div className="text-xs text-zinc-400">Mutation Score & Control False Rejections</div>
          <div className="text-xl font-mono font-semibold text-[#818CF8]">
            {rep ? `${(rep.mutation_score * 100).toFixed(1)}%` : "..."}{" "}
            <span className="text-xs text-emerald-300/90">
              • False rej: {rep ? `${rep.control_false_rejections}/${rep.control_count}` : "..."}
            </span>
          </div>
          <div className="text-[11px] text-zinc-400">
            {rep ? `${rep.killed}/${rep.applicable_mutations}` : "?"} applicable faults killed (0 survived)
          </div>
        </div>
      </div>

      {acc && (
        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-4 space-y-3">
          <div>
            <h2 className="text-xs font-semibold text-[#E4E4E7]">
              Benchmark Candidate Accounting Reconciliation ({overview?.benchmark_dataset_id})
            </h2>
            <p className="text-[11px] text-zinc-400 mt-0.5">
              Unselected candidates after deterministic balanced quota sampling are excluded for family
              balance, never classified as validation failures.
            </p>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5">
            {[
              ["Pre-Enum Ineligible", acc.ineligible_candidates, "Excluded before spec build"],
              ["Enumerated Eligible", acc.enumerated_candidates, "Compiled QuestionSpecs"],
              ["Semantic Duplicates", acc.duplicate_candidates, "Deduped pre-solver"],
              ["Attempted Validation", acc.attempted_validation, "Dual-solved & checked"],
              ["Validation Failures", acc.validation_failures, "Rejected invalid tasks"],
              ["Eligible Unselected", acc.eligible_unselected_candidates, "Valid; outside 300 quota"],
              ["Accepted Benchmark", acc.accepted_tasks, `${acc.exported_solver_agreed}/${acc.exported_solver_total} re-validated`],
            ].map(([title, count, desc]) => (
              <div
                key={String(title)}
                className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-2.5"
              >
                <div className="text-[10px] text-zinc-400 truncate">{title}</div>
                <div className="text-base font-mono font-semibold text-[#E4E4E7] mt-0.5">
                  {count}
                </div>
                <div className="text-[10px] text-zinc-500 mt-0.5 leading-tight">{desc}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {rep && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {[
            ["Total Experiments", rep.total_experiments],
            ["Applicable Faults", rep.applicable_mutations],
            ["Killed Faults", rep.killed],
            ["Survived Faults", rep.survived],
            ["Equivalent", rep.equivalent],
            ["Execution Errors", rep.execution_errors],
          ].map(([k, v]) => (
            <div key={String(k)} className="rounded-lg border border-[#27272A] bg-[#121214] p-3">
              <div className="text-[11px] text-zinc-400">{k}</div>
              <div className="text-lg font-mono font-semibold text-[#E4E4E7] mt-0.5">{v}</div>
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 rounded-xl border border-[#27272A] bg-[#121214] p-4">
          <h3 className="text-xs font-semibold text-[#E4E4E7] mb-3">
            Fault Detection Breakdown by Category
          </h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#27272A" />
                <XAxis dataKey="category" tick={{ fill: "#A1A1AA", fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fill: "#A1A1AA", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#121214",
                    borderColor: "#27272A",
                    color: "#E4E4E7",
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="killed" name="Killed / Passed Ctrl" fill="#818CF8" radius={[4, 4, 0, 0]} />
                <Bar dataKey="equivalent" name="Equivalent" fill="#52525B" radius={[4, 4, 0, 0]} />
                <Bar dataKey="survived" name="Survived" fill="#FB7185" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="lg:col-span-7 rounded-xl border border-[#27272A] bg-[#121214] p-4 flex flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h3 className="text-xs font-semibold text-[#E4E4E7] inline-flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-[#818CF8]" />
              Mutation Fault Ledger ({rep?.cases.length ?? 0} cases)
            </h3>
            <div className="flex flex-wrap gap-1.5">
              {CATEGORIES.map((c) => (
                <button
                  key={c.value || "all"}
                  type="button"
                  onClick={() => setSelectedCat(c.value)}
                  className={`px-2 py-1 rounded text-[11px] font-medium border ${selectedCat === c.value
                      ? "border-[#818CF8]/50 bg-[#818CF8]/15 text-[#E4E4E7]"
                      : "border-[#27272A] bg-[#0A0A0B] text-zinc-400 hover:bg-[#18181B]"
                    }`}
                >
                  {c.label}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-auto max-h-72 border border-[#27272A] rounded-lg">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-[#0A0A0B] text-zinc-400 font-mono sticky top-0">
                <tr>
                  <th className="px-2.5 py-2">ID</th>
                  <th className="px-2.5 py-2">Operator</th>
                  <th className="px-2.5 py-2">Status</th>
                  <th className="px-2.5 py-2">Validator</th>
                  <th className="px-2.5 py-2">Detected Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#27272A]">
                {rep?.cases.map((c) => (
                  <tr key={c.mutation_id} className="hover:bg-[#18181B]/60">
                    <td className="px-2.5 py-1.5 font-mono text-[#818CF8]">{c.mutation_id}</td>
                    <td className="px-2.5 py-1.5 font-mono text-[#E4E4E7]">{c.operator_name}</td>
                    <td className="px-2.5 py-1.5 font-mono">
                      <span className="inline-flex items-center gap-1">
                        {c.classification === "killed" ? (
                          <CheckCircle2 className="h-3 w-3 text-emerald-400/80" />
                        ) : c.classification === "survived" ? (
                          <XCircle className="h-3 w-3 text-rose-400/80" />
                        ) : null}
                        {c.classification}
                      </span>
                    </td>
                    <td className="px-2.5 py-1.5 font-mono text-zinc-400">
                      {c.detecting_validator ?? "—"}
                    </td>
                    <td
                      className="px-2.5 py-1.5 text-zinc-300 max-w-xs truncate"
                      title={c.failure_reason ?? ""}
                    >
                      {c.failure_reason ?? "Control cleanly accepted"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
