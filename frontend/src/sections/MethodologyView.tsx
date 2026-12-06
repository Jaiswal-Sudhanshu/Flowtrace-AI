import { useEffect, useState } from "react";
import { Download, Terminal } from "lucide-react";
import { api } from "../api/client";
import type {
  DatasetStatsResponse,
  DatasetSummaryItem,
  ExperimentRecord,
} from "../types/api";

interface Props {
  datasets: DatasetSummaryItem[];
  experiments: ExperimentRecord[];
}

export function MethodologyView({ datasets, experiments }: Props) {
  const [statsMap, setStatsMap] = useState<Record<string, DatasetStatsResponse>>({});

  useEffect(() => {
    datasets.forEach((d) => {
      api
        .getDatasetStats(d.dataset_id)
        .then((s) => setStatsMap((prev) => ({ ...prev, [d.dataset_id]: s })))
        .catch(() => {});
    });
  }, [datasets]);

  return (
    <div className="space-y-6">
      <div className="border-b border-[#27272A] pb-4">
        <h1 className="text-xl font-semibold text-[#E4E4E7]">
          Methodology, Semantics & Reproducibility
        </h1>
        <p className="text-xs text-zinc-400 mt-1">
          Formal connectivity definitions, independent solver guarantees, counterfactual
          protocols, limitations, checksums, and reproducible CLI commands.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E4E4E7]">
            1. Physical vs. Operational Graph Semantics
          </h2>
          <p className="text-xs text-zinc-300 leading-relaxed">
            Every `SceneGraph` induces two distinct deterministic directed graphs without LLM
            involvement:
          </p>
          <ul className="text-xs text-zinc-300 space-y-1.5 list-disc pl-5">
            <li>
              <strong>Physical Graph (G_phys)</strong>: All directed edges (`source_id -&gt;
              target_id`) regardless of operating state. Bridge-arc crossings (`⌒`) do{" "}
              <em>not</em> connect pipelines.
            </li>
            <li>
              <strong>Operational Graph (G_op)</strong>: Edge `(u, v)` permits flow iff `e.state ==
              "open"`, `u` is operational (`active`, `on`, or `open`), and `v` is operational.
            </li>
            <li>
              <strong>Simple Paths & Sentinels</strong>: Path queries forbid vertex repetition across
              cycles and emit `"UNREACHABLE"` when blocked.
            </li>
          </ul>
          <div className="overflow-x-auto border border-[#27272A] rounded-lg mt-2">
            <table className="w-full text-left text-[11px]">
              <thead className="bg-[#0A0A0B] text-zinc-400 font-mono">
                <tr>
                  <th className="px-2.5 py-1.5">Component</th>
                  <th className="px-2.5 py-1.5">Permitting State</th>
                  <th className="px-2.5 py-1.5">Blocking States</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#27272A] font-mono text-[#E4E4E7]">
                <tr><td className="px-2.5 py-1">source_tank</td><td className="px-2.5 py-1 text-emerald-300/90">active</td><td className="px-2.5 py-1 text-rose-300/90">empty, isolated</td></tr>
                <tr><td className="px-2.5 py-1">destination_tank</td><td className="px-2.5 py-1 text-emerald-300/90">active</td><td className="px-2.5 py-1 text-rose-300/90">full, isolated</td></tr>
                <tr><td className="px-2.5 py-1">pump</td><td className="px-2.5 py-1 text-emerald-300/90">on</td><td className="px-2.5 py-1 text-rose-300/90">off, fault</td></tr>
                <tr><td className="px-2.5 py-1">valve</td><td className="px-2.5 py-1 text-emerald-300/90">open</td><td className="px-2.5 py-1 text-rose-300/90">closed, fault</td></tr>
                <tr><td className="px-2.5 py-1">check_valve / filter / junction</td><td className="px-2.5 py-1 text-emerald-300/90">active</td><td className="px-2.5 py-1 text-rose-300/90">blocked</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E4E4E7]">
            2. Ground Truth, Counterfactuals & Limitations
          </h2>
          <ul className="text-xs text-zinc-300 space-y-2 list-disc pl-5 leading-relaxed">
            <li>
              <strong>Seeded Reproducibility</strong>: Local SHA-256 derived `SeedContext` objects
              guarantee cross-platform determinism without global mutable RNG state.
            </li>
            <li>
              <strong>Dual Independent Solvers</strong>: `NetworkXSolver` is cross-validated against
              pure-Python `NativePythonSolver` (zero shared graph helpers or NetworkX imports).
            </li>
            <li>
              <strong>Counterfactual & Appearance Twins</strong>: Enforces strict layout invariance,
              canonical semantic diff (`1` for semantic twins, `0` for appearance twins), and
              Pillow/NumPy pixel diff masks.
            </li>
            <li>
              <strong>Strict Evaluation Protocol</strong>: Models receive opaque `ModelFacingTask`
              inputs cleanly; only strict outer-fenced JSON (`{"{\"answer\": ...}"}`) is accepted.
            </li>
            <li>
              <strong>Limitations</strong>: Difficulty levels L1–L5 and complexity metadata are
              structural proxies, not calibrated cognitive difficulties. FlowTrace models simplified
              connectivity rather than pressure drop, fluid flow rate, or certified P&amp;ID safety.
            </li>
          </ul>
        </div>
      </div>

      <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-3">
        <h2 className="text-sm font-semibold text-[#E4E4E7]">
          Dataset Provenance & SHA-256 Checksums
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {datasets.map((d) => {
            const st = statsMap[d.dataset_id];
            return (
              <div
                key={d.dataset_id}
                className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3 text-xs space-y-1.5"
              >
                <div className="flex items-center justify-between font-mono">
                  <span className="text-[#818CF8] font-semibold">
                    {d.folder_name} ({d.dataset_id})
                  </span>
                  <span className="text-zinc-400">
                    kind={d.dataset_kind} • seed={d.master_seed}
                  </span>
                </div>
                {st?.checksums &&
                  Object.entries(st.checksums).map(([k, v]) => (
                    <div key={k} className="font-mono text-[10px] text-zinc-400 truncate">
                      {k}: <span className="text-zinc-300">{v}</span>
                    </div>
                  ))}
              </div>
            );
          })}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E4E4E7] inline-flex items-center gap-2">
            <Terminal className="h-4 w-4 text-[#818CF8]" /> Exact Reproduction CLI Commands
          </h2>
          <pre className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3.5 text-[11px] font-mono text-zinc-200 overflow-x-auto leading-relaxed">
{`python -m flowtrace generate-scenes --count 30 --seed 42 --difficulty mixed --output datasets/phase02_demo
python -m flowtrace generate-tasks --scenes datasets/phase02_demo --count 300 --seed 42 --output datasets/phase03_benchmark
python -m flowtrace generate-twins --dataset datasets/phase03_benchmark --count 100 --seed 42 --output datasets/phase04_twins
python -m flowtrace mutation-test --dataset datasets/phase04_twins --output reports/mutation_report.json
python -m flowtrace evaluate --dataset datasets/phase03_benchmark --provider mock --model mock-vision-v1 --count 20 --mode both --seed 42 --max-requests 40
python -m flowtrace evaluate-twins --dataset datasets/phase04_twins --provider mock --model mock-twin-v1 --pairs 20 --seed 42 --max-requests 40`}
          </pre>
        </div>

        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-3">
          <h2 className="text-sm font-semibold text-[#E4E4E7]">
            Downloadable Experiment Reports
          </h2>
          <div className="space-y-2 max-h-60 overflow-y-auto">
            {experiments.map((e) => (
              <div
                key={e.experiment_id}
                className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-2.5 flex flex-wrap items-center justify-between gap-2 text-xs"
              >
                <div className="font-mono">
                  <span className="text-[#818CF8]">{e.experiment_id}</span>{" "}
                  <span className="text-zinc-400">
                    [{e.execution_kind.toUpperCase()}] {e.requested_model}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  {(
                    [
                      ["experiment_summary.json", "Summary JSON"],
                      ["task_results.csv", "Tasks CSV"],
                      ["question_family_metrics.csv", "Families CSV"],
                      ["research_report.md", "Report MD"],
                    ] as const
                  ).map(([fname, label]) => (
                    <a
                      key={fname}
                      href={`/api/reports/${encodeURIComponent(e.experiment_id)}/download/${fname}`}
                      className="px-2 py-1 rounded border border-[#27272A] bg-[#121214] text-[#E4E4E7] hover:bg-[#18181B] inline-flex items-center gap-1"
                    >
                      <Download className="h-3 w-3 text-[#818CF8]" /> {label}
                    </a>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
