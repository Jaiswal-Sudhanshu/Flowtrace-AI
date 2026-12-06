import type {
  DatasetStatsResponse,
  DatasetSummaryItem,
  ExperimentAnalyticsReport,
  ExperimentRecord,
  MutationCategory,
  MutationLabResponse,
  OverviewStats,
  PaginatedTasksResponse,
  PaginatedTwinsResponse,
  PairCategory,
  PlaygroundSceneItem,
  PlaygroundSimulateResponse,
  TaskDetailResponse,
  TwinPairExplorerItem,
} from "../types/api";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      // ignore non-json body
    }
    throw new ApiError(detail, res.status);
  }
  return (await res.json()) as T;
}

export function formatAnswer(val: unknown): string {
  if (val === null || val === undefined) return "—";
  if (Array.isArray(val)) return val.length === 0 ? "[]" : `[${val.join(", ")}]`;
  return String(val);
}

export function formatRatioPct(ratio: { numerator: number; denominator: number; value: number | null }): string {
  if (ratio.value === null || ratio.denominator === 0) {
    return `Not evaluated (${ratio.numerator}/${ratio.denominator})`;
  }
  return `${(ratio.value * 100).toFixed(1)}% (${ratio.numerator}/${ratio.denominator})`;
}

export const api = {
  getOverview: () => fetchJson<OverviewStats>("/api/overview"),
  getDatasets: () => fetchJson<DatasetSummaryItem[]>("/api/datasets"),
  getDatasetStats: (datasetId: string) =>
    fetchJson<DatasetStatsResponse>(`/api/datasets/${encodeURIComponent(datasetId)}/stats`),

  getTasks: (
    datasetId: string,
    params: {
      search?: string;
      question_family?: string;
      difficulty?: number | null;
      topology_family?: string;
      answer_type?: string;
      validation_status?: string;
      limit?: number;
      offset?: number;
    },
  ) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set("search", params.search);
    if (params.question_family) qs.set("question_family", params.question_family);
    if (params.difficulty) qs.set("difficulty", String(params.difficulty));
    if (params.topology_family) qs.set("topology_family", params.topology_family);
    if (params.answer_type) qs.set("answer_type", params.answer_type);
    if (params.validation_status) qs.set("validation_status", params.validation_status);
    qs.set("limit", String(params.limit ?? 24));
    qs.set("offset", String(params.offset ?? 0));
    return fetchJson<PaginatedTasksResponse>(
      `/api/datasets/${encodeURIComponent(datasetId)}/tasks?${qs.toString()}`,
    );
  },

  getTaskDetail: (datasetId: string, taskId: string) =>
    fetchJson<TaskDetailResponse>(
      `/api/datasets/${encodeURIComponent(datasetId)}/tasks/${encodeURIComponent(taskId)}`,
    ),

  searchTwins: (params: {
    dataset_id?: string;
    pair_category?: string;
    intervention_operator?: string;
    question_family?: string;
    difficulty?: number | null;
    experiment_id?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params.dataset_id) qs.set("dataset_id", params.dataset_id);
    if (params.pair_category) qs.set("pair_category", params.pair_category);
    if (params.intervention_operator)
      qs.set("intervention_operator", params.intervention_operator);
    if (params.question_family) qs.set("question_family", params.question_family);
    if (params.difficulty) qs.set("difficulty", String(params.difficulty));
    if (params.experiment_id) qs.set("experiment_id", params.experiment_id);
    qs.set("limit", String(params.limit ?? 12));
    qs.set("offset", String(params.offset ?? 0));
    return fetchJson<PaginatedTwinsResponse>(`/api/twins/search?${qs.toString()}`);
  },

  getRandomTwin: (params: {
    dataset_id?: string;
    pair_category?: PairCategory | "";
    experiment_id?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params.dataset_id) qs.set("dataset_id", params.dataset_id);
    if (params.pair_category) qs.set("pair_category", params.pair_category);
    if (params.experiment_id) qs.set("experiment_id", params.experiment_id);
    return fetchJson<TwinPairExplorerItem>(`/api/twins/random?${qs.toString()}`);
  },

  getExperiments: () => fetchJson<ExperimentRecord[]>("/api/experiments?include_mock=true"),

  getExperimentMetrics: (experimentId: string) =>
    fetchJson<ExperimentAnalyticsReport>(
      `/api/experiments/${encodeURIComponent(experimentId)}/metrics`,
    ),

  getMutationReport: (category?: MutationCategory | "") => {
    const qs = category ? `?category=${encodeURIComponent(category)}` : "";
    return fetchJson<MutationLabResponse>(`/api/validation/mutation${qs}`);
  },

  getPlaygroundScenes: () => fetchJson<PlaygroundSceneItem[]>("/api/playground/scenes"),

  simulatePlayground: (payload: {
    dataset_id: string;
    scene_id: string;
    target_component_id: string;
    task_id: string;
  }) =>
    fetchJson<PlaygroundSimulateResponse>("/api/playground/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
};
