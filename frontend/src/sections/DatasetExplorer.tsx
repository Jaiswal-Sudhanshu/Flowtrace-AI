import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  EyeOff,
  Maximize2,
  Search,
  ShieldAlert,
} from "lucide-react";
import { api, formatAnswer } from "../api/client";
import type {
  DatasetSummaryItem,
  PaginatedTasksResponse,
  TaskDetailResponse,
} from "../types/api";
import { ImageModal } from "../components/ImageModal";

interface Props {
  datasets: DatasetSummaryItem[];
}

const PAGE_SIZE = 20;

export function DatasetExplorer({ datasets }: Props) {
  const benchmarkDatasets = datasets.filter((d) => d.dataset_kind === "benchmark");
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>(
    benchmarkDatasets[benchmarkDatasets.length - 1]?.dataset_id ?? "",
  );
  const [search, setSearch] = useState("");
  const [questionFamily, setQuestionFamily] = useState("");
  const [difficulty, setDifficulty] = useState<number | null>(null);
  const [topologyFamily, setTopologyFamily] = useState("");
  const [answerType, setAnswerType] = useState("");
  const [validationStatus, setValidationStatus] = useState("");
  const [offset, setOffset] = useState(0);

  const [listData, setListData] = useState<PaginatedTasksResponse | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string>("");
  const [detail, setDetail] = useState<TaskDetailResponse | null>(null);
  const [revealAnswer, setRevealAnswer] = useState(false);
  const [zoomSrc, setZoomSrc] = useState<{ src: string; title: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!selectedDatasetId && benchmarkDatasets.length > 0) {
      setSelectedDatasetId(benchmarkDatasets[benchmarkDatasets.length - 1].dataset_id);
    }
  }, [benchmarkDatasets, selectedDatasetId]);

  useEffect(() => {
    if (!selectedDatasetId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .getTasks(selectedDatasetId, {
        search,
        question_family: questionFamily,
        difficulty,
        topology_family: topologyFamily,
        answer_type: answerType,
        validation_status: validationStatus,
        limit: PAGE_SIZE,
        offset,
      })
      .then((res) => {
        if (cancelled) return;
        setListData(res);
        if (res.items.length > 0 && !res.items.some((i) => i.task_id === selectedTaskId)) {
          setSelectedTaskId(res.items[0].task_id);
        } else if (res.items.length === 0) {
          setSelectedTaskId("");
          setDetail(null);
        }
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
  }, [
    selectedDatasetId,
    search,
    questionFamily,
    difficulty,
    topologyFamily,
    answerType,
    validationStatus,
    offset,
  ]);

  useEffect(() => {
    if (!selectedDatasetId || !selectedTaskId) return;
    let cancelled = false;
    setRevealAnswer(false);
    api
      .getTaskDetail(selectedDatasetId, selectedTaskId)
      .then((d) => {
        if (!cancelled) setDetail(d);
      })
      .catch((err) => {
        if (!cancelled) setError(String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedDatasetId, selectedTaskId]);

  const total = listData?.total ?? 0;
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(total, offset + PAGE_SIZE);

  return (
    <div className="space-y-5">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-3 border-b border-[#27272A] pb-4">
        <div>
          <h1 className="text-xl font-semibold text-[#E4E4E7]">Dataset Explorer</h1>
          <p className="text-xs text-zinc-400 mt-1">
            Server-paginated browser over validated synthetic tasks, dual deterministic solvers,
            and structural complexity metadata. Model-facing endpoints strictly exclude answers.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="text-zinc-400">Dataset:</span>
          <select
            value={selectedDatasetId}
            onChange={(e) => {
              setSelectedDatasetId(e.target.value);
              setOffset(0);
            }}
            className="rounded-md bg-[#121214] border border-[#27272A] px-2.5 py-1.5 text-xs font-mono text-[#E4E4E7]"
          >
            {benchmarkDatasets.map((d) => (
              <option key={d.dataset_id} value={d.dataset_id}>
                {d.folder_name} ({d.dataset_id})
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="rounded-xl border border-[#27272A] bg-[#121214] p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <div className="relative">
          <Search className="h-3.5 w-3.5 text-zinc-400 absolute left-2.5 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setOffset(0);
            }}
            placeholder="Search task ID or prompt..."
            className="w-full pl-8 pr-2.5 py-1.5 rounded-md bg-[#0A0A0B] border border-[#27272A] text-xs text-[#E4E4E7] placeholder:text-zinc-500"
          />
        </div>

        <select
          value={questionFamily}
          onChange={(e) => {
            setQuestionFamily(e.target.value);
            setOffset(0);
          }}
          className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
        >
          <option value="">All Question Families</option>
          {listData?.facets.question_families.map((f) => (
            <option key={f} value={f}>
              {f}
            </option>
          ))}
        </select>

        <select
          value={difficulty ?? ""}
          onChange={(e) => {
            setDifficulty(e.target.value ? Number(e.target.value) : null);
            setOffset(0);
          }}
          className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
        >
          <option value="">All Difficulties</option>
          {listData?.facets.difficulties.map((d) => (
            <option key={d} value={d}>
              Level L{d}
            </option>
          ))}
        </select>

        <select
          value={topologyFamily}
          onChange={(e) => {
            setTopologyFamily(e.target.value);
            setOffset(0);
          }}
          className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
        >
          <option value="">All Topologies</option>
          {listData?.facets.topologies.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>

        <select
          value={answerType}
          onChange={(e) => {
            setAnswerType(e.target.value);
            setOffset(0);
          }}
          className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
        >
          <option value="">All Answer Types</option>
          {listData?.facets.answer_types.map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>

        <select
          value={validationStatus}
          onChange={(e) => {
            setValidationStatus(e.target.value);
            setOffset(0);
          }}
          className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
        >
          <option value="">All Validation States</option>
          {listData?.facets.validation_statuses.map((v) => (
            <option key={v} value={v}>
              {v}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-900/50 bg-rose-950/20 p-3 text-xs text-rose-200/90">
          {error}
        </div>
      )}

      {/* Split Browser + Detail */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-5 rounded-xl border border-[#27272A] bg-[#121214] flex flex-col overflow-hidden">
          <div className="px-4 py-2.5 border-b border-[#27272A] flex items-center justify-between text-xs text-zinc-400">
            <span>
              Showing <strong className="text-[#E4E4E7] font-mono">{pageStart}-{pageEnd}</strong> of{" "}
              <strong className="text-[#E4E4E7] font-mono">{total}</strong> tasks
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                className="p-1 rounded border border-[#27272A] disabled:opacity-40 hover:bg-[#18181B]"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                disabled={offset + PAGE_SIZE >= total}
                onClick={() => setOffset(offset + PAGE_SIZE)}
                className="p-1 rounded border border-[#27272A] disabled:opacity-40 hover:bg-[#18181B]"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>

          <div className="divide-y divide-[#27272A] max-h-[680px] overflow-y-auto">
            {loading && !listData && (
              <div className="p-6 text-xs text-zinc-400">Loading tasks...</div>
            )}
            {!loading && listData?.items.length === 0 && (
              <div className="p-6 text-xs text-zinc-400">
                No tasks match the current filter criteria.
              </div>
            )}
            {listData?.items.map((item) => {
              const active = item.task_id === selectedTaskId;
              return (
                <button
                  key={item.task_id}
                  type="button"
                  onClick={() => setSelectedTaskId(item.task_id)}
                  className={`w-full text-left p-3 transition-colors flex gap-3 ${
                    active ? "bg-[#18181B]" : "hover:bg-[#161619]"
                  }`}
                >
                  <img
                    src={item.image_url}
                    alt={item.scene_id}
                    loading="lazy"
                    className="w-20 h-12 object-cover rounded border border-[#27272A] bg-white shrink-0"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`text-[11px] font-mono truncate ${
                          active ? "text-[#818CF8]" : "text-[#E4E4E7]"
                        }`}
                      >
                        {item.task_id}
                      </span>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#0A0A0B] border border-[#27272A] text-zinc-300">
                        L{item.scene_difficulty} • {item.topology_family}
                      </span>
                    </div>
                    <div className="text-xs text-zinc-300 line-clamp-2 mt-1">{item.question}</div>
                    <div className="mt-1 flex items-center gap-2 text-[10px] font-mono text-zinc-500">
                      <span>{item.question_family}</span>
                      <span>•</span>
                      <span>{item.answer_type}</span>
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right Detail Inspector */}
        <div className="lg:col-span-7 rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-4">
          {!detail ? (
            <div className="text-xs text-zinc-400 py-12 text-center">
              Select a benchmark task to inspect its diagram, complexity metrics, and dual-solver
              reference proofs.
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#27272A] pb-3">
                <div>
                  <div className="text-xs font-mono text-[#818CF8]">
                    {detail.task_id} <span className="text-zinc-600">•</span> {detail.scene_id}
                  </div>
                  <div className="text-[11px] text-zinc-400 mt-0.5">
                    {detail.question_family} • {detail.topology_family} • Difficulty L
                    {detail.scene_difficulty} • Type{" "}
                    <code className="text-[#E4E4E7]">{detail.answer_type}</code>
                  </div>
                </div>
                <span
                  className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono border ${
                    detail.validation_status === "valid"
                      ? "border-emerald-800/50 bg-emerald-950/30 text-emerald-300/90"
                      : "border-rose-800/50 bg-rose-950/30 text-rose-300/90"
                  }`}
                >
                  {detail.validation_status === "valid" ? (
                    <CheckCircle2 className="h-3 w-3" />
                  ) : (
                    <ShieldAlert className="h-3 w-3" />
                  )}
                  {detail.validation_status}
                </span>
              </div>

              <div className="relative group rounded-lg border border-[#27272A] bg-[#0A0A0B] p-2">
                <img
                  src={detail.image_url}
                  alt={detail.scene_id}
                  className="w-full h-auto rounded bg-white cursor-zoom-in"
                  onClick={() =>
                    setZoomSrc({
                      src: detail.image_url,
                      title: `${detail.task_id} (${detail.scene_id})`,
                    })
                  }
                />
                <button
                  type="button"
                  onClick={() =>
                    setZoomSrc({
                      src: detail.image_url,
                      title: `${detail.task_id} (${detail.scene_id})`,
                    })
                  }
                  className="absolute top-4 right-4 px-2.5 py-1.5 rounded-md bg-[#121214]/90 border border-[#27272A] text-xs text-[#E4E4E7] inline-flex items-center gap-1.5 hover:bg-[#18181B]"
                >
                  <Maximize2 className="h-3.5 w-3.5" /> Zoom
                </button>
              </div>

              <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-4 space-y-3">
                <div className="text-xs font-semibold uppercase tracking-wide text-[#818CF8]">
                  Visual Reasoning Question
                </div>
                <p className="text-sm text-[#E4E4E7] leading-relaxed">{detail.question}</p>

                <div className="pt-2 border-t border-[#27272A] flex flex-wrap items-center justify-between gap-3">
                  <button
                    type="button"
                    onClick={() => setRevealAnswer((r) => !r)}
                    className="px-3 py-1.5 rounded-md bg-[#818CF8]/15 border border-[#818CF8]/40 text-[#E4E4E7] text-xs font-semibold hover:bg-[#818CF8]/25 inline-flex items-center gap-1.5"
                  >
                    {revealAnswer ? (
                      <EyeOff className="h-3.5 w-3.5 text-[#818CF8]" />
                    ) : (
                      <Eye className="h-3.5 w-3.5 text-[#818CF8]" />
                    )}
                    {revealAnswer ? "Hide Reference Answer" : "Reveal Reference Answer"}
                  </button>
                  <span className="text-[11px] text-zinc-400">
                    Try solving from the diagram before revealing dual-solver ground truth.
                  </span>
                </div>

                {revealAnswer && (
                  <div className="mt-3 space-y-2.5 rounded-md border border-emerald-800/40 bg-emerald-950/15 p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs text-emerald-300/90 font-semibold">
                        Verified Reference Answer
                      </span>
                      <code className="text-sm font-mono text-emerald-200 font-semibold">
                        {formatAnswer(detail.reference_answer)}
                      </code>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                      <div className="rounded border border-[#27272A] bg-[#121214] p-2">
                        <div className="text-zinc-400 font-mono">
                          Primary ({detail.primary_solver_result.solver_name})
                        </div>
                        <div className="text-[#E4E4E7] font-mono mt-0.5">
                          {formatAnswer(detail.primary_solver_result.answer)}
                        </div>
                        <div className="text-zinc-400 mt-0.5">
                          {detail.primary_solver_result.explanation}
                        </div>
                      </div>
                      <div className="rounded border border-[#27272A] bg-[#121214] p-2">
                        <div className="text-zinc-400 font-mono">
                          Secondary ({detail.secondary_solver_result.solver_name})
                        </div>
                        <div className="text-[#E4E4E7] font-mono mt-0.5">
                          {formatAnswer(detail.secondary_solver_result.answer)}
                        </div>
                        <div className="text-zinc-400 mt-0.5">Independent pure-Python BFS/DFS</div>
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-400 mb-2">
                  Structural Complexity Metadata (Deterministic Scene Proxies)
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs font-mono">
                  <div className="p-2 rounded bg-[#121214] border border-[#27272A]">
                    <div className="text-[10px] text-zinc-400">Depth</div>
                    <div className="text-[#E4E4E7]">{detail.complexity.reasoning_depth}</div>
                  </div>
                  <div className="p-2 rounded bg-[#121214] border border-[#27272A]">
                    <div className="text-[10px] text-zinc-400">Min Path Len</div>
                    <div className="text-[#E4E4E7]">
                      {detail.complexity.min_relevant_path_length ?? "N/A"}
                    </div>
                  </div>
                  <div className="p-2 rounded bg-[#121214] border border-[#27272A]">
                    <div className="text-[10px] text-zinc-400">Relevant / Distractor</div>
                    <div className="text-[#E4E4E7]">
                      {detail.complexity.relevant_component_count} /{" "}
                      {detail.complexity.distractor_component_count}
                    </div>
                  </div>
                  <div className="p-2 rounded bg-[#121214] border border-[#27272A]">
                    <div className="text-[10px] text-zinc-400">Cycle Present</div>
                    <div className="text-[#E4E4E7]">
                      {detail.complexity.has_directed_cycle ? "Yes" : "No"}
                    </div>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      <ImageModal
        src={zoomSrc?.src ?? null}
        title={zoomSrc?.title ?? ""}
        onClose={() => setZoomSrc(null)}
      />
    </div>
  );
}
