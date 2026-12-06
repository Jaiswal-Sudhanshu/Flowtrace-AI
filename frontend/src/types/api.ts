export type PairCategory =
  | "answer_changing_semantic"
  | "answer_preserving_semantic"
  | "appearance_only";

export type MutationCategory =
  | "ground_truth"
  | "graph"
  | "rendering"
  | "twin_integrity"
  | "solver"
  | "control";

export interface MetricRatio {
  numerator: number;
  denominator: number;
  value: number | null;
}

export interface CandidateAccounting {
  enumerated_candidates: number;
  ineligible_candidates: number;
  duplicate_candidates: number;
  attempted_validation: number;
  validation_failures: number;
  eligible_unselected_candidates: number;
  accepted_tasks: number;
  pre_selection_solver_agreed: number;
  pre_selection_solver_total: number;
  exported_solver_agreed: number;
  exported_solver_total: number;
}

export interface OverviewStats {
  benchmark_dataset_id: string | null;
  twin_dataset_id: string | null;
  accepted_benchmark_tasks: number | null;
  total_task_candidates: number | null;
  rejected_benchmark_tasks: number | null;
  benchmark_accounting: CandidateAccounting | null;
  unique_scenes: number | null;
  question_families_count: number;
  question_families: string[];
  topology_families_count: number;
  topology_families: string[];
  accepted_twin_pairs: number | null;
  twin_attempted_candidates: number | null;
  twin_rejected_candidates: number | null;
  twin_category_distribution: Record<string, number>;
  solver_agreement_rate: number | null;
  solver_disagreement_count: number | null;
  mutation_score: number | null;
  mutation_total_experiments: number | null;
  mutation_applicable: number | null;
  mutation_killed: number | null;
  mutation_survived: number | null;
  mutation_equivalent: number | null;
  mutation_errors: number | null;
  control_false_rejection_rate: number | null;
  live_experiments_count: number;
  successful_live_experiments_count: number;
  mock_experiments_count: number;
  provider_credentials_configured: Record<string, boolean>;
  live_evaluation_status: "available" | "blocked" | "pending";
  live_blocker_summary: string | null;
}

export interface DatasetSummaryItem {
  dataset_id: string;
  dataset_kind: string;
  folder_name: string;
  master_seed: number;
  source_dataset_id: string | null;
  has_validation_report: boolean;
}

export interface DatasetStatsResponse {
  dataset_id: string;
  dataset_kind: string;
  folder_name: string;
  master_seed: number;
  checksums: Record<string, string>;
  generation_report: Record<string, unknown> | null;
  validation_report: Record<string, unknown> | null;
}

export interface TaskBrowserItem {
  task_id: string;
  scene_id: string;
  question_family: string;
  scene_difficulty: number;
  topology_family: string;
  answer_type: string;
  validation_status: string;
  question: string;
  image_url: string;
  reasoning_depth: number;
  solver_agree: boolean;
}

export interface TaskFacets {
  question_families: string[];
  difficulties: number[];
  topologies: string[];
  answer_types: string[];
  validation_statuses: string[];
}

export interface PaginatedTasksResponse {
  dataset_id: string;
  total: number;
  limit: number;
  offset: number;
  items: TaskBrowserItem[];
  facets: TaskFacets;
}

export interface SolverResult {
  solver_name: string;
  success: boolean;
  answer: unknown;
  error: string | null;
  explanation: string;
}

export interface TaskComplexityMetadata {
  reasoning_depth: number;
  min_relevant_path_length: number | null;
  branch_count: number;
  relevant_state_dependent_components: number;
  alternative_path_count: number | null;
  relevant_component_count: number;
  distractor_component_count: number;
  has_directed_cycle: boolean;
}

export interface TaskDetailResponse {
  dataset_id: string;
  task_id: string;
  scene_id: string;
  seed: number;
  question_family: string;
  question_spec: Record<string, unknown>;
  question: string;
  image_url: string;
  svg_url: string | null;
  answer_type: string;
  reference_answer: unknown;
  scene_difficulty: number;
  topology_family: string;
  theme: string;
  complexity: TaskComplexityMetadata;
  primary_solver_result: SolverResult;
  secondary_solver_result: SolverResult;
  validation_status: string;
  response_format_instructions: string;
}

export interface TwinModelComparison {
  experiment_id: string;
  execution_kind: "live" | "mock";
  provider: string;
  requested_model: string;
  orig_status: string;
  twin_status: string;
  orig_parsed_answer: unknown;
  twin_parsed_answer: unknown;
  orig_raw_response: string | null;
  twin_raw_response: string | null;
  orig_correct: boolean;
  twin_correct: boolean;
  pair_complete: boolean;
  answer_changed: boolean | null;
  classification:
    | "correctly_changed"
    | "incorrect_persistence"
    | "incorrect_change"
    | "correct_preservation"
    | "incomplete";
}

export interface TwinPairExplorerItem {
  dataset_id: string;
  pair_id: string;
  original_task_id: string;
  twin_task_id: string;
  original_scene_id: string;
  twin_scene_id: string;
  question_family: string;
  scene_difficulty: number;
  topology_family: string;
  answer_type: string;
  pair_category: PairCategory;
  intervention_operator: string;
  target_id: string | null;
  original_value: unknown;
  modified_value: unknown;
  intervention_explanation: string;
  expected_answer_relationship: string;
  verified_answer_relationship: string;
  question: string;
  original_reference_answer: unknown;
  twin_reference_answer: unknown;
  original_image_url: string;
  twin_image_url: string;
  mask_image_url: string | null;
  layout_invariance_verified: boolean;
  semantic_difference_count: number;
  changed_pixel_count: number;
  changed_pixel_fraction: number;
  solvers_agreed_original: boolean;
  solvers_agreed_twin: boolean;
  model_comparison: TwinModelComparison | null;
}

export interface TwinFacets {
  pair_categories: string[];
  intervention_operators: string[];
  question_families: string[];
  difficulties: number[];
}

export interface PaginatedTwinsResponse {
  dataset_id: string;
  total: number;
  limit: number;
  offset: number;
  items: TwinPairExplorerItem[];
  facets: TwinFacets;
}

export interface ExperimentRecord {
  experiment_id: string;
  execution_kind: "live" | "mock";
  provider: string;
  requested_model: string;
  returned_model: string | null;
  dataset_id: string;
  dataset_kind: "benchmark" | "twins";
  dataset_checksum: string;
  modes: string[];
  prompt_version: string;
  prompt_hash: string;
  sampling_seed: number;
  status: string;
  created_at_utc: string;
  updated_at_utc: string;
  requests_attempted: number;
  requests_succeeded: number;
  requests_failed: number;
  retries_used: number;
  total_input_tokens: number | null;
  total_output_tokens: number | null;
  estimated_cost_usd: number | null;
}

export interface ModeMetricsSummary {
  mode: string;
  total_attempted: number;
  valid_completed: number;
  correct_count: number;
  incorrect_count: number;
  invalid_format_count: number;
  api_failure_count: number;
  timeout_count: number;
  rate_limit_count: number;
  skipped_count: number;
  valid_accuracy: MetricRatio;
  end_to_end_accuracy: MetricRatio;
  completion_rate: MetricRatio;
  invalid_response_rate: MetricRatio;
  api_failure_rate: MetricRatio;
  macro_family_accuracy: number | null;
  mean_latency_ms: number | null;
  median_latency_ms: number | null;
  total_input_tokens: number | null;
  total_output_tokens: number | null;
  estimated_cost_usd: number | null;
}

export interface AblationMetrics {
  matched_task_count: number;
  matched_valid_both: number;
  image_only_correct: number;
  question_only_correct: number;
  both_correct: number;
  neither_correct: number;
  image_accuracy: MetricRatio;
  question_only_accuracy: MetricRatio;
  visual_grounding_gain_pp: number | null;
  incomplete_or_failed_count: number;
}

export interface PairEvaluationMetrics {
  total_pairs: number;
  evaluated_predictions: number;
  missing_response_count: number;
  api_error_count: number;
  parse_error_count: number;
  baseline_accuracy: MetricRatio;
  semantic_twin_accuracy: MetricRatio;
  joint_pair_accuracy: MetricRatio;
  conditional_counterfactual_accuracy: MetricRatio;
  appearance_robustness: MetricRatio;
  answer_preserving_consistency: MetricRatio;
  semantic_answer_change_rate: MetricRatio;
  semantic_correct_change_rate: MetricRatio;
}

export interface CounterfactualAnalyticsSummary {
  pair_metrics: PairEvaluationMetrics;
  incomplete_pair_count: number;
  incorrect_answer_persistence_rate: MetricRatio;
  answer_preserving_control_accuracy: MetricRatio;
  by_category: Record<string, MetricRatio>;
  by_operator: Record<string, MetricRatio>;
}

export interface FailureCaseRecord {
  experiment_id: string;
  task_id: string;
  pair_id: string | null;
  evaluation_mode: string;
  image_path: string;
  question: string;
  reference_answer: unknown;
  twin_reference_answer: unknown;
  raw_response: string | null;
  parsed_answer: unknown;
  twin_raw_response: string | null;
  twin_parsed_answer: unknown;
  question_family: string;
  scene_difficulty: number;
  topology_family: string;
  pair_category: string | null;
  intervention_operator: string | null;
  status: string;
  failure_category: string;
  error_reason: string | null;
}

export interface ExperimentAnalyticsReport {
  experiment: ExperimentRecord;
  sampling_config: {
    dataset_path: string;
    dataset_kind: string;
    dataset_id: string;
    dataset_checksum: string;
    seed: number;
    count: number;
    strategy: string;
    selected_task_ids: string[];
    selected_pair_ids: string[];
  };
  mode_summaries: Record<string, ModeMetricsSummary>;
  ablation: AblationMetrics | null;
  counterfactual: CounterfactualAnalyticsSummary | null;
  by_question_family: Record<string, Record<string, MetricRatio>>;
  by_difficulty: Record<string, Record<string, MetricRatio>>;
  by_topology: Record<string, Record<string, MetricRatio>>;
  by_answer_type: Record<string, Record<string, MetricRatio>>;
  by_complexity_depth: Record<string, Record<string, MetricRatio>>;
  failure_counts: Record<string, number>;
  representative_failures: FailureCaseRecord[];
  notes: string[];
}

export interface MutationCaseResult {
  mutation_id: string;
  category: MutationCategory;
  operator_name: string;
  artifact_id: string;
  expected_outcome: string;
  actual_outcome: string;
  classification: "killed" | "survived" | "equivalent" | "error";
  detecting_validator: string | null;
  failure_reason: string | null;
  duration_ms: number;
}

export interface MutationReport {
  dataset_id: string;
  total_experiments: number;
  applicable_mutations: number;
  killed: number;
  survived: number;
  equivalent: number;
  execution_errors: number;
  mutation_score: number;
  control_count: number;
  control_false_rejections: number;
  control_false_rejection_rate: number;
  duration_seconds: number;
  category_breakdown: Record<string, Record<string, number>>;
  surviving_mutation_ids: string[];
  cases: MutationCaseResult[];
}

export interface MutationLabResponse {
  report: MutationReport;
  selected_category: MutationCategory | null;
}

export interface PlaygroundSceneItem {
  dataset_id: string;
  scene_id: string;
  topology_family: string;
  difficulty: number;
  components: {
    component_id: string;
    component_type: string;
    current_state: string;
    toggleable_next_state: string;
  }[];
  questions: {
    task_id: string;
    question_family: string;
    question: string;
    answer_type: string;
  }[];
}

export interface PlaygroundSimulateResponse {
  scene_id: string;
  target_component_id: string;
  intervention_description: string;
  question: string;
  answer_type: string;
  before_svg: string;
  after_svg: string;
  before_primary: SolverResult;
  before_secondary: SolverResult;
  after_primary: SolverResult;
  after_secondary: SolverResult;
  answer_changed: boolean;
  solvers_agreed_before: boolean;
  solvers_agreed_after: boolean;
}
