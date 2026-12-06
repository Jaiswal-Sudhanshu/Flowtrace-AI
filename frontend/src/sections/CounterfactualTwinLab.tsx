import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Layers,
  Maximize2,
  Play,
  Shuffle,
  SlidersHorizontal,
  XCircle,
} from "lucide-react";
import { api, formatAnswer } from "../api/client";
import type {
  ExperimentRecord,
  PaginatedTwinsResponse,
  PairCategory,
  PlaygroundSceneItem,
  PlaygroundSimulateResponse,
  TwinPairExplorerItem,
} from "../types/api";
import { ImageModal } from "../components/ImageModal";

interface Props {
  experiments: ExperimentRecord[];
}

type ViewMode = "side_by_side" | "original" | "twin" | "mask";

const PAGE_SIZE = 10;

export function CounterfactualTwinLab({ experiments }: Props) {
  const [subTab, setSubTab] = useState<"twin_lab" | "playground">("twin_lab");

  const [pairCategory, setPairCategory] = useState<PairCategory | "">("");
  const [operator, setOperator] = useState("");
  const [questionFamily, setQuestionFamily] = useState("");
  const [difficulty, setDifficulty] = useState<number | null>(null);
  const [overlayExpId, setOverlayExpId] = useState<string>(
    experiments.find((e) => e.dataset_kind === "twins")?.experiment_id ?? "",
  );
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<PaginatedTwinsResponse | null>(null);
  const [selectedPair, setSelectedPair] = useState<TwinPairExplorerItem | null>(null);
  const [viewMode, setViewMode] = useState<ViewMode>("side_by_side");
  const [zoomSrc, setZoomSrc] = useState<{ src: string; title: string } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [pgScenes, setPgScenes] = useState<PlaygroundSceneItem[]>([]);
  const [pgSceneId, setPgSceneId] = useState("");
  const [pgCompId, setPgCompId] = useState("");
  const [pgTaskId, setPgTaskId] = useState("");
  const [pgResult, setPgResult] = useState<PlaygroundSimulateResponse | null>(null);
  const [pgLoading, setPgLoading] = useState(false);

  const twinExperiments = experiments.filter((e) => e.dataset_kind === "twins");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .searchTwins({
        pair_category: pairCategory,
        intervention_operator: operator,
        question_family: questionFamily,
        difficulty,
        experiment_id: overlayExpId || undefined,
        limit: PAGE_SIZE,
        offset,
      })
      .then((res) => {
        if (cancelled) return;
        setData(res);
        if (res.items.length > 0 && !res.items.some((p) => p.pair_id === selectedPair?.pair_id)) {
          setSelectedPair(res.items[0]);
        } else if (res.items.length === 0) {
          setSelectedPair(null);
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
  }, [pairCategory, operator, questionFamily, difficulty, overlayExpId, offset]);

  useEffect(() => {
    if (subTab !== "playground" || pgScenes.length > 0) return;
    api
      .getPlaygroundScenes()
      .then((scenes) => {
        setPgScenes(scenes);
        if (scenes.length > 0) {
          setPgSceneId(scenes[0].scene_id);
          setPgCompId(scenes[0].components[0]?.component_id ?? "");
          setPgTaskId(scenes[0].questions[0]?.task_id ?? "");
        }
      })
      .catch((err) => setError(String(err)));
  }, [subTab, pgScenes.length]);

  const handleRandomPair = async () => {
    try {
      const p = await api.getRandomTwin({
        pair_category: pairCategory,
        experiment_id: overlayExpId || undefined,
      });
      setSelectedPair(p);
    } catch (err) {
      setError(String(err));
    }
  };

  const handleSimulate = async () => {
    const sc = pgScenes.find((s) => s.scene_id === pgSceneId);
    if (!sc || !pgCompId || !pgTaskId) return;
    setPgLoading(true);
    setError(null);
    try {
      const res = await api.simulatePlayground({
        dataset_id: sc.dataset_id,
        scene_id: sc.scene_id,
        target_component_id: pgCompId,
        task_id: pgTaskId,
      });
      setPgResult(res);
    } catch (err) {
      setError(String(err));
    } finally {
      setPgLoading(false);
    }
  };

  const activePgScene = pgScenes.find((s) => s.scene_id === pgSceneId);

  const badgeForModelOverlay = (cls: string) => {
    if (cls === "correctly_changed")
      return {
        text: "Correctly Changed Answer",
        clsName: "border-emerald-800/50 bg-emerald-950/30 text-emerald-300/90",
      };
    if (cls === "correct_preservation")
      return {
        text: "Correct Answer Preservation",
        clsName: "border-emerald-800/50 bg-emerald-950/30 text-emerald-300/90",
      };
    if (cls === "incorrect_persistence")
      return {
        text: "Incorrect Answer Persistence",
        clsName: "border-rose-800/50 bg-rose-950/30 text-rose-300/90",
      };
    if (cls === "incorrect_change")
      return {
        text: "Incorrect Change",
        clsName: "border-rose-800/50 bg-rose-950/30 text-rose-300/90",
      };
    return { text: "Incomplete", clsName: "border-[#27272A] bg-[#18181B] text-zinc-300" };
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-3 border-b border-[#27272A] pb-4">
        <div>
          <h1 className="text-xl font-semibold text-[#E4E4E7]">Counterfactual Twin Lab</h1>
          <p className="text-xs text-zinc-400 mt-1">
            Layout-invariant paired evaluation: answer-changing semantic interventions,
            answer-preserving semantic controls, and appearance-only visual robustness checks.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSubTab("twin_lab")}
            className={`px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors ${
              subTab === "twin_lab"
                ? "border-[#818CF8]/50 bg-[#818CF8]/15 text-[#E4E4E7]"
                : "border-[#27272A] bg-[#121214] text-zinc-400 hover:bg-[#18181B]"
            }`}
          >
            Twin Pair Explorer ({data?.total ?? "..."})
          </button>
          <button
            type="button"
            onClick={() => setSubTab("playground")}
            className={`px-3 py-1.5 rounded-md text-xs font-semibold border transition-colors inline-flex items-center gap-1.5 ${
              subTab === "playground"
                ? "border-[#818CF8]/50 bg-[#818CF8]/15 text-[#E4E4E7]"
                : "border-[#27272A] bg-[#121214] text-zinc-400 hover:bg-[#18181B]"
            }`}
          >
            <SlidersHorizontal className="h-3.5 w-3.5 text-[#818CF8]" /> Deterministic Playground
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-900/50 bg-rose-950/20 p-3 text-xs text-rose-200/90">
          {error}
        </div>
      )}

      {subTab === "twin_lab" ? (
        <>
          <div className="rounded-xl border border-[#27272A] bg-[#121214] p-3.5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
            <select
              value={pairCategory}
              onChange={(e) => {
                setPairCategory(e.target.value as PairCategory | "");
                setOffset(0);
              }}
              className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
            >
              <option value="">All Pair Categories</option>
              <option value="answer_changing_semantic">Answer-Changing Semantic</option>
              <option value="answer_preserving_semantic">Answer-Preserving Control</option>
              <option value="appearance_only">Appearance-Only Twin</option>
            </select>

            <select
              value={operator}
              onChange={(e) => {
                setOperator(e.target.value);
                setOffset(0);
              }}
              className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
            >
              <option value="">All Operators</option>
              {data?.facets.intervention_operators.map((op) => (
                <option key={op} value={op}>
                  {op}
                </option>
              ))}
            </select>

            <select
              value={questionFamily}
              onChange={(e) => {
                setQuestionFamily(e.target.value);
                setOffset(0);
              }}
              className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
            >
              <option value="">All Question Families</option>
              {data?.facets.question_families.map((f) => (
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
              {data?.facets.difficulties.map((d) => (
                <option key={d} value={d}>
                  Level L{d}
                </option>
              ))}
            </select>

            <select
              value={overlayExpId}
              onChange={(e) => setOverlayExpId(e.target.value)}
              className="rounded-md bg-[#0A0A0B] border border-[#27272A] px-2 py-1.5 text-xs text-[#E4E4E7]"
            >
              <option value="">No Model Overlay</option>
              {twinExperiments.map((e) => (
                <option key={e.experiment_id} value={e.experiment_id}>
                  [{e.execution_kind.toUpperCase()}] {e.requested_model} ({e.experiment_id})
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={handleRandomPair}
              className="rounded-md border border-[#818CF8]/40 bg-[#818CF8]/15 px-3 py-1.5 text-xs font-semibold text-[#E4E4E7] hover:bg-[#818CF8]/25 inline-flex items-center justify-center gap-1.5"
            >
              <Shuffle className="h-3.5 w-3.5 text-[#818CF8]" /> Random Pair
            </button>
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
            <div className="xl:col-span-4 rounded-xl border border-[#27272A] bg-[#121214] flex flex-col overflow-hidden">
              <div className="px-4 py-2.5 border-b border-[#27272A] flex items-center justify-between text-xs text-zinc-400">
                <span>
                  {data
                    ? `${offset + 1}-${Math.min(data.total, offset + PAGE_SIZE)} of ${data.total}`
                    : "..."}{" "}
                  pairs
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
                    disabled={!data || offset + PAGE_SIZE >= data.total}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                    className="p-1 rounded border border-[#27272A] disabled:opacity-40 hover:bg-[#18181B]"
                  >
                    <ChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="divide-y divide-[#27272A] max-h-[700px] overflow-y-auto">
                {loading && !data && (
                  <div className="p-5 text-xs text-zinc-400">Loading pairs...</div>
                )}
                {data?.items.map((p) => {
                  const isSel = selectedPair?.pair_id === p.pair_id;
                  return (
                    <button
                      key={p.pair_id}
                      type="button"
                      onClick={() => setSelectedPair(p)}
                      className={`w-full text-left p-3 transition-colors ${
                        isSel ? "bg-[#18181B]" : "hover:bg-[#161619]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span
                          className={`text-[11px] font-mono ${
                            isSel ? "text-[#818CF8]" : "text-[#E4E4E7]"
                          }`}
                        >
                          {p.pair_id}
                        </span>
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-[#0A0A0B] border border-[#27272A] text-zinc-300">
                          {p.intervention_operator}
                        </span>
                      </div>
                      <div className="text-xs text-zinc-300 line-clamp-2 mt-1">{p.question}</div>
                      <div className="mt-1.5 flex items-center justify-between text-[10px] font-mono text-zinc-500">
                        <span>{p.pair_category}</span>
                        <span>
                          L{p.scene_difficulty} • {p.verified_answer_relationship}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="xl:col-span-8 rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-4">
              {!selectedPair ? (
                <div className="text-xs text-zinc-400 py-12 text-center">
                  Select a twin pair to inspect original vs. counterfactual diagrams and diff masks.
                </div>
              ) : (
                <>
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#27272A] pb-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-xs font-mono text-[#818CF8]">
                          {selectedPair.pair_id}
                        </span>
                        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#0A0A0B] border border-[#27272A] text-zinc-300">
                          {selectedPair.pair_category}
                        </span>
                      </div>
                      <div className="text-xs text-zinc-300 mt-1">
                        {selectedPair.intervention_explanation}
                      </div>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {(
                        [
                          ["side_by_side", "Side-by-Side"],
                          ["original", "Original"],
                          ["twin", "Modified"],
                          ["mask", "Diff Mask"],
                        ] as const
                      ).map(([m, label]) => (
                        <button
                          key={m}
                          type="button"
                          disabled={m === "mask" && !selectedPair.mask_image_url}
                          onClick={() => setViewMode(m)}
                          className={`px-2.5 py-1 rounded text-[11px] font-semibold border transition-colors disabled:opacity-35 ${
                            viewMode === m
                              ? "border-[#818CF8]/50 bg-[#818CF8]/15 text-[#E4E4E7]"
                              : "border-[#27272A] bg-[#0A0A0B] text-zinc-400 hover:bg-[#18181B]"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3">
                    <div className="text-[10px] font-mono uppercase text-zinc-400">
                      Identical Paired Question ({selectedPair.question_family} • L
                      {selectedPair.scene_difficulty})
                    </div>
                    <div className="text-sm text-[#E4E4E7] mt-1">{selectedPair.question}</div>
                  </div>

                  <div
                    className={`grid gap-3 ${
                      viewMode === "side_by_side" ? "grid-cols-1 md:grid-cols-2" : "grid-cols-1"
                    }`}
                  >
                    {(viewMode === "side_by_side" || viewMode === "original") && (
                      <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-2.5">
                        <div className="flex items-center justify-between text-[11px] font-mono text-zinc-300 mb-2">
                          <span>Original ({selectedPair.original_scene_id})</span>
                          <button
                            type="button"
                            onClick={() =>
                              setZoomSrc({
                                src: selectedPair.original_image_url,
                                title: `Original ${selectedPair.pair_id}`,
                              })
                            }
                            className="text-[#818CF8] hover:text-indigo-300 inline-flex items-center gap-1"
                          >
                            <Maximize2 className="h-3 w-3" /> Zoom
                          </button>
                        </div>
                        <img
                          src={selectedPair.original_image_url}
                          alt="Original schematic"
                          className="w-full h-auto rounded bg-white cursor-zoom-in"
                          onClick={() =>
                            setZoomSrc({
                              src: selectedPair.original_image_url,
                              title: `Original ${selectedPair.pair_id}`,
                            })
                          }
                        />
                      </div>
                    )}

                    {(viewMode === "side_by_side" || viewMode === "twin") && (
                      <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-2.5">
                        <div className="flex items-center justify-between text-[11px] font-mono text-zinc-300 mb-2">
                          <span>Modified Twin ({selectedPair.twin_scene_id})</span>
                          <button
                            type="button"
                            onClick={() =>
                              setZoomSrc({
                                src: selectedPair.twin_image_url,
                                title: `Modified Twin ${selectedPair.pair_id}`,
                              })
                            }
                            className="text-[#818CF8] hover:text-indigo-300 inline-flex items-center gap-1"
                          >
                            <Maximize2 className="h-3 w-3" /> Zoom
                          </button>
                        </div>
                        <img
                          src={selectedPair.twin_image_url}
                          alt="Modified twin schematic"
                          className="w-full h-auto rounded bg-white cursor-zoom-in"
                          onClick={() =>
                            setZoomSrc({
                              src: selectedPair.twin_image_url,
                              title: `Modified Twin ${selectedPair.pair_id}`,
                            })
                          }
                        />
                      </div>
                    )}

                    {viewMode === "mask" && selectedPair.mask_image_url && (
                      <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-2.5">
                        <div className="flex items-center justify-between text-[11px] font-mono text-zinc-300 mb-2">
                          <span>
                            Changed-Pixel Visual Diff Mask ({selectedPair.changed_pixel_count} px /{" "}
                            {(selectedPair.changed_pixel_fraction * 100).toFixed(3)}%)
                          </span>
                          <button
                            type="button"
                            onClick={() =>
                              setZoomSrc({
                                src: selectedPair.mask_image_url!,
                                title: `Visual Diff Mask ${selectedPair.pair_id}`,
                              })
                            }
                            className="text-[#818CF8] hover:text-indigo-300 inline-flex items-center gap-1"
                          >
                            <Maximize2 className="h-3 w-3" /> Zoom
                          </button>
                        </div>
                        <img
                          src={selectedPair.mask_image_url}
                          alt="Visual diff mask"
                          className="w-full h-auto rounded cursor-zoom-in"
                          onClick={() =>
                            setZoomSrc({
                              src: selectedPair.mask_image_url!,
                              title: `Visual Diff Mask ${selectedPair.pair_id}`,
                            })
                          }
                        />
                      </div>
                    )}
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3">
                      <div className="text-[11px] text-zinc-400">Original Reference Answer</div>
                      <div className="text-base font-mono text-[#E4E4E7] mt-1">
                        {formatAnswer(selectedPair.original_reference_answer)}
                      </div>
                    </div>
                    <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3">
                      <div className="text-[11px] text-zinc-400">Modified Reference Answer</div>
                      <div className="text-base font-mono text-[#818CF8] mt-1">
                        {formatAnswer(selectedPair.twin_reference_answer)}
                      </div>
                    </div>
                    <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3 space-y-1 text-[11px] font-mono">
                      <div className="flex justify-between">
                        <span className="text-zinc-400">Relationship</span>
                        <span className="text-[#E4E4E7]">
                          {selectedPair.verified_answer_relationship}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-zinc-400">Semantic Diff</span>
                        <span className="text-[#E4E4E7]">
                          {selectedPair.semantic_difference_count}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-zinc-400">Layout Invariant</span>
                        <span
                          className={
                            selectedPair.layout_invariance_verified
                              ? "text-emerald-300/90"
                              : "text-rose-300/90"
                          }
                        >
                          {String(selectedPair.layout_invariance_verified)}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-zinc-400">Solvers Agree</span>
                        <span
                          className={
                            selectedPair.solvers_agreed_original && selectedPair.solvers_agreed_twin
                              ? "text-emerald-300/90"
                              : "text-rose-300/90"
                          }
                        >
                          {selectedPair.solvers_agreed_original && selectedPair.solvers_agreed_twin
                            ? "100% Both"
                            : "Mismatch"}
                        </span>
                      </div>
                    </div>
                  </div>

                  {selectedPair.model_comparison ? (
                    <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-4 space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="text-xs font-semibold text-[#E4E4E7]">
                          Persisted Model Response Overlay (
                          <span className="font-mono text-[#818CF8]">
                            {selectedPair.model_comparison.requested_model}
                          </span>{" "}
                          •{" "}
                          <span className="font-mono uppercase text-zinc-400">
                            {selectedPair.model_comparison.execution_kind}
                          </span>
                          )
                        </div>
                        <span
                          className={`text-[11px] font-mono px-2 py-0.5 rounded border ${
                            badgeForModelOverlay(selectedPair.model_comparison.classification).clsName
                          }`}
                        >
                          {badgeForModelOverlay(selectedPair.model_comparison.classification).text}
                        </span>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs font-mono">
                        <div className="p-2.5 rounded bg-[#121214] border border-[#27272A]">
                          <span className="text-zinc-400">Original Prediction: </span>
                          <span
                            className={
                              selectedPair.model_comparison.orig_correct
                                ? "text-emerald-300/90"
                                : "text-rose-300/90"
                            }
                          >
                            {formatAnswer(selectedPair.model_comparison.orig_parsed_answer)}
                          </span>
                        </div>
                        <div className="p-2.5 rounded bg-[#121214] border border-[#27272A]">
                          <span className="text-zinc-400">Twin Prediction: </span>
                          <span
                            className={
                              selectedPair.model_comparison.twin_correct
                                ? "text-emerald-300/90"
                                : "text-rose-300/90"
                            }
                          >
                            {formatAnswer(selectedPair.model_comparison.twin_parsed_answer)}
                          </span>
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] px-3.5 py-2.5 text-[11px] text-zinc-400 flex items-center gap-2">
                      <Layers className="h-3.5 w-3.5 text-zinc-500" />
                      {overlayExpId
                        ? "This pair was not included in the selected experiment sample (FlowTrace never invents unevaluated model outputs)."
                        : "Select a twin evaluation experiment above to overlay persisted predictions if available."}
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </>
      ) : (
        <div className="rounded-xl border border-[#27272A] bg-[#121214] p-5 space-y-5">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-[#27272A] pb-3">
            <div>
              <h2 className="text-sm font-semibold text-[#E4E4E7]">
                Deterministic Scene Playground (Zero LLM Calls)
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Toggle one valve or pump state in-memory, re-render the SVG using the Python
                renderer, and recompute ground truth via both independent deterministic solvers.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Validated Scene</label>
              <select
                value={pgSceneId}
                onChange={(e) => {
                  const sid = e.target.value;
                  setPgSceneId(sid);
                  const found = pgScenes.find((s) => s.scene_id === sid);
                  setPgCompId(found?.components[0]?.component_id ?? "");
                  setPgTaskId(found?.questions[0]?.task_id ?? "");
                  setPgResult(null);
                }}
                className="w-full rounded-md bg-[#0A0A0B] border border-[#27272A] px-2.5 py-1.5 text-xs font-mono text-[#E4E4E7]"
              >
                {pgScenes.map((s) => (
                  <option key={s.scene_id} value={s.scene_id}>
                    {s.scene_id} ({s.topology_family} L{s.difficulty})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">
                Toggle Component State
              </label>
              <select
                value={pgCompId}
                onChange={(e) => setPgCompId(e.target.value)}
                className="w-full rounded-md bg-[#0A0A0B] border border-[#27272A] px-2.5 py-1.5 text-xs font-mono text-[#E4E4E7]"
              >
                {activePgScene?.components.map((c) => (
                  <option key={c.component_id} value={c.component_id}>
                    {c.component_id} ({c.component_type}: {c.current_state} -&gt;{" "}
                    {c.toggleable_next_state})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-[11px] text-zinc-400 mb-1">Reasoning Query</label>
              <select
                value={pgTaskId}
                onChange={(e) => setPgTaskId(e.target.value)}
                className="w-full rounded-md bg-[#0A0A0B] border border-[#27272A] px-2.5 py-1.5 text-xs text-[#E4E4E7]"
              >
                {activePgScene?.questions.map((q) => (
                  <option key={q.task_id} value={q.task_id}>
                    [{q.question_family}] {q.question.slice(0, 60)}...
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              disabled={pgLoading || !activePgScene}
              onClick={handleSimulate}
              className="px-4 py-2 rounded-md bg-[#818CF8]/15 border border-[#818CF8]/40 text-[#E4E4E7] text-xs font-semibold hover:bg-[#818CF8]/25 inline-flex items-center justify-center gap-1.5 disabled:opacity-40"
            >
              <Play className="h-3.5 w-3.5 text-[#818CF8]" />{" "}
              {pgLoading ? "Recomputing..." : "Toggle & Re-Solve"}
            </button>
          </div>

          {pgResult && (
            <div className="space-y-4 pt-2">
              <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3 flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs text-[#E4E4E7]">
                  <strong className="text-[#818CF8]">{pgResult.intervention_description}</strong> —{" "}
                  {pgResult.question}
                </div>
                <span
                  className={`text-xs font-mono px-2 py-0.5 rounded border ${
                    pgResult.answer_changed
                      ? "border-[#818CF8]/40 bg-[#818CF8]/15 text-[#E4E4E7]"
                      : "border-[#27272A] bg-[#121214] text-zinc-300"
                  }`}
                >
                  {pgResult.answer_changed ? "Answer Changed" : "Answer Preserved"}
                </span>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3 space-y-2">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <span className="text-zinc-300">Before Toggle</span>
                    <span className="text-[#E4E4E7]">
                      Ans: <strong>{formatAnswer(pgResult.before_primary.answer)}</strong>
                    </span>
                  </div>
                  <div
                    className="rounded bg-white overflow-hidden [&>svg]:w-full [&>svg]:h-auto"
                    dangerouslySetInnerHTML={{ __html: pgResult.before_svg }}
                  />
                  <div className="text-[11px] font-mono text-zinc-400 flex items-center gap-1.5">
                    {pgResult.solvers_agreed_before ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400/80" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 text-rose-400/80" />
                    )}
                    NetworkX={formatAnswer(pgResult.before_primary.answer)} • NativePython=
                    {formatAnswer(pgResult.before_secondary.answer)}
                  </div>
                </div>

                <div className="rounded-lg border border-[#27272A] bg-[#0A0A0B] p-3 space-y-2">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <span className="text-[#818CF8]">After Toggle</span>
                    <span className="text-[#E4E4E7]">
                      Ans: <strong>{formatAnswer(pgResult.after_primary.answer)}</strong>
                    </span>
                  </div>
                  <div
                    className="rounded bg-white overflow-hidden [&>svg]:w-full [&>svg]:h-auto"
                    dangerouslySetInnerHTML={{ __html: pgResult.after_svg }}
                  />
                  <div className="text-[11px] font-mono text-zinc-400 flex items-center gap-1.5">
                    {pgResult.solvers_agreed_after ? (
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400/80" />
                    ) : (
                      <XCircle className="h-3.5 w-3.5 text-rose-400/80" />
                    )}
                    NetworkX={formatAnswer(pgResult.after_primary.answer)} • NativePython=
                    {formatAnswer(pgResult.after_secondary.answer)}
                  </div>
                </div>
              </div>
            </div>
          )}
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
