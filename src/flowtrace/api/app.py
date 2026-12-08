"""FastAPI application providing health and read-only research dashboard endpoints."""

from __future__ import annotations

import json
import os
import random
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from flowtrace import __version__
from flowtrace.api.bootstrap import bootstrap_historical_experiments
from flowtrace.api.dashboard_service import (
    MutationLabResponse,
    OverviewStatsResponse,
    PaginatedTasksResponse,
    PaginatedTwinsResponse,
    PlaygroundSceneItem,
    PlaygroundSimulateRequest,
    PlaygroundSimulateResponse,
    TaskBrowserItem,
    TaskDetailResponse,
    TaskFacets,
    TwinFacets,
    TwinPairExplorerItem,
    build_overview_stats,
    build_twin_explorer_items,
    list_playground_scenes,
    load_benchmark_tasks,
    resolve_safe_dataset_file,
    run_playground_simulation,
    scan_datasets,
    validate_allowed_report_filename,
)
from flowtrace.config import FlowTraceConfig, load_config
from flowtrace.evaluation.analytics import compute_experiment_analytics
from flowtrace.evaluation.reports import generate_experiment_report
from flowtrace.evaluation.store import ExperimentStore
from flowtrace.schemas.counterfactual import (
    CounterfactualPairRecord,
    InterventionOperator,
    PairCategory,
)
from flowtrace.schemas.evaluation import (
    ExperimentAnalyticsReport,
    ExperimentRecord,
    FailureCaseRecord,
    SamplingConfig,
)
from flowtrace.schemas.mutation import MutationCategory, MutationReport
from flowtrace.schemas.question import QuestionFamily
from flowtrace.schemas.task import AnswerType, ValidationStatus, compare_answers

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class HealthResponse(BaseModel):
    """Schema for the `/health` and `/api/health` endpoint responses."""

    status: str
    service: str
    version: str
    environment: str
    phase: str
    timestamp_utc: str


class DatasetSummaryItem(BaseModel):
    """Sanitized read-only dataset catalog entry (without absolute host paths)."""

    dataset_id: str
    dataset_kind: str
    folder_name: str
    master_seed: int
    source_dataset_id: str | None = None
    has_validation_report: bool


class ExperimentDetailResponse(BaseModel):
    """Experiment metadata paired with stored sampling config (no secrets)."""

    experiment: ExperimentRecord
    sampling_config: SamplingConfig
    task_count: int
    pair_count: int


class PairCatalogItem(BaseModel):
    """Read-only twin pair inspection entry served via `/api/pairs`."""

    dataset_id: str
    pair_id: str
    original_task_id: str
    twin_task_id: str
    question_family: str
    scene_difficulty: int
    topology_family: str
    pair_category: PairCategory
    intervention_operator: str
    target_id: str | None = None
    expected_answer_relationship: str
    verified_answer_relationship: str
    question: str
    original_reference_answer: Any
    twin_reference_answer: Any
    original_image_path: str
    twin_image_path: str
    mask_path: str | None = None


def _validate_safe_id(identifier: str) -> str:
    if not _SAFE_ID_RE.match(identifier):
        raise HTTPException(status_code=422, detail=f"Invalid identifier format: {identifier!r}")
    return identifier


def create_app(config: FlowTraceConfig | None = None) -> FastAPI:
    """Create and configure the FlowTrace FastAPI application (strictly read-only)."""
    resolved_config = config if config is not None else load_config()

    application = FastAPI(
        title="FlowTrace AI API",
        version=__version__,
        description=(
            "Read-only backend API for FlowTrace AI — Automated synthetic visual reasoning "
            "benchmark, datasets, counterfactual twins, validation lab, and experiment analytics."
        ),
    )
    application.state.config = resolved_config

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:10000",
            "http://localhost:10000",
        ],
        allow_origin_regex=r"^https://[a-zA-Z0-9-]+\.onrender\.com$",
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    def _get_store() -> ExperimentStore:
        cfg: FlowTraceConfig = application.state.config
        return ExperimentStore(cfg.paths.sqlite_path)

    bootstrap_historical_experiments(resolved_config, _get_store())

    def _get_dataset_entry(dataset_id: str) -> tuple[str, Path, dict[str, Any]]:
        ds_id = _validate_safe_id(dataset_id)
        cfg: FlowTraceConfig = application.state.config
        catalog = scan_datasets(cfg.paths.datasets_dir)
        if ds_id not in catalog:
            raise HTTPException(status_code=404, detail=f"Dataset {ds_id!r} not found.")
        return catalog[ds_id]

    @application.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        """Return service health and version metadata without exposing secrets."""
        cfg: FlowTraceConfig = application.state.config
        return HealthResponse(
            status="ok",
            service="flowtrace-api",
            version=__version__,
            environment=cfg.environment,
            phase="phase-01-foundation",
            timestamp_utc=datetime.now(UTC).isoformat(),
        )

    @application.get("/api/health", response_model=HealthResponse, tags=["system"])
    def api_health() -> HealthResponse:
        """Return Phase 07 service health and version metadata without exposing secrets."""
        cfg: FlowTraceConfig = application.state.config
        return HealthResponse(
            status="ok",
            service="flowtrace-api",
            version=__version__,
            environment=cfg.environment,
            phase="phase-07-visual-dashboard",
            timestamp_utc=datetime.now(UTC).isoformat(),
        )

    @application.get("/api/overview", response_model=OverviewStatsResponse, tags=["overview"])
    def get_overview() -> OverviewStatsResponse:
        """Return real benchmark, twin, solver, mutation, and experiment overview stats."""
        cfg: FlowTraceConfig = application.state.config
        return build_overview_stats(cfg, _get_store())

    @application.get("/api/datasets", response_model=list[DatasetSummaryItem], tags=["datasets"])
    def list_datasets() -> list[DatasetSummaryItem]:
        """List validated FlowTrace datasets discovered in the configured datasets directory."""
        cfg: FlowTraceConfig = application.state.config
        catalog = scan_datasets(cfg.paths.datasets_dir)
        out: list[DatasetSummaryItem] = []
        for ds_id, (kind, ds_path, raw) in catalog.items():
            src_id = (
                raw.get("source_tasks_dataset_id")
                or raw.get("source_scenes_dataset_id")
            )
            out.append(
                DatasetSummaryItem(
                    dataset_id=ds_id,
                    dataset_kind=kind,
                    folder_name=ds_path.name,
                    master_seed=int(raw.get("master_seed", 0)),
                    source_dataset_id=src_id,
                    has_validation_report=(ds_path / "validation_report.json").is_file(),
                )
            )
        return out

    @application.get("/api/datasets/{dataset_id}/stats", tags=["datasets"])
    def dataset_stats(dataset_id: str) -> dict[str, Any]:
        """Return generation & validation statistics for one dataset without host paths."""
        kind, ds_path, raw = _get_dataset_entry(dataset_id)
        gen_path = ds_path / "generation_report.json"
        val_path = ds_path / "validation_report.json"
        return {
            "dataset_id": dataset_id,
            "dataset_kind": kind,
            "folder_name": ds_path.name,
            "master_seed": raw.get("master_seed"),
            "checksums": raw.get("checksums", {}),
            "generation_report": (
                json.loads(gen_path.read_text(encoding="utf-8"))
                if gen_path.is_file()
                else None
            ),
            "validation_report": (
                json.loads(val_path.read_text(encoding="utf-8"))
                if val_path.is_file()
                else None
            ),
        }

    @application.get("/api/datasets/{dataset_id}/validation-report", tags=["datasets"])
    def download_dataset_validation(dataset_id: str) -> Response:
        """Download raw JSON validation report for a dataset."""
        _, ds_path, _ = _get_dataset_entry(dataset_id)
        val_path = ds_path / "validation_report.json"
        if not val_path.is_file():
            raise HTTPException(status_code=404, detail="Validation report not found.")
        return Response(
            content=val_path.read_text(encoding="utf-8"),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{dataset_id}_validation_report.json"'
            },
        )

    @application.get(
        "/api/datasets/{dataset_id}/tasks",
        response_model=PaginatedTasksResponse,
        tags=["datasets"],
    )
    def list_dataset_tasks(
        dataset_id: str,
        search: str | None = Query(default=None),
        question_family: QuestionFamily | None = Query(default=None),
        difficulty: int | None = Query(default=None, ge=1, le=5),
        topology_family: str | None = Query(default=None),
        answer_type: AnswerType | None = Query(default=None),
        validation_status: ValidationStatus | None = Query(default=None),
        limit: int = Query(default=24, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ) -> PaginatedTasksResponse:
        """Server-side paginated, searchable, filterable task listing."""
        ds_id = _validate_safe_id(dataset_id)
        _, ds_path, _ = _get_dataset_entry(ds_id)
        all_tasks = load_benchmark_tasks(ds_path)

        facets = TaskFacets(
            question_families=sorted({t.question_family.value for t in all_tasks}),
            difficulties=sorted({t.scene_difficulty for t in all_tasks}),
            topologies=sorted({t.topology_family for t in all_tasks}),
            answer_types=sorted({t.answer_type.value for t in all_tasks}),
            validation_statuses=sorted({t.validation_status.value for t in all_tasks}),
        )

        q_norm = search.strip().lower() if search and search.strip() else None
        filtered = []
        for t in all_tasks:
            if q_norm and q_norm not in t.task_id.lower() and q_norm not in t.question.lower():
                continue
            if question_family and t.question_family != question_family:
                continue
            if difficulty is not None and t.scene_difficulty != difficulty:
                continue
            if topology_family and t.topology_family != topology_family:
                continue
            if answer_type and t.answer_type != answer_type:
                continue
            if validation_status and t.validation_status != validation_status:
                continue
            filtered.append(t)

        page = filtered[offset : offset + limit]
        items = [
            TaskBrowserItem(
                task_id=t.task_id,
                scene_id=t.scene_id,
                question_family=t.question_family,
                scene_difficulty=t.scene_difficulty,
                topology_family=t.topology_family,
                answer_type=t.answer_type,
                validation_status=t.validation_status,
                question=t.question,
                image_url=f"/api/datasets/{ds_id}/files/{t.image_path}",
                reasoning_depth=t.complexity.reasoning_depth,
                solver_agree=(
                    t.primary_solver_result.success
                    and t.secondary_solver_result.success
                    and compare_answers(
                        t.answer_type,
                        t.primary_solver_result.answer,
                        t.secondary_solver_result.answer,
                    )
                ),
            )
            for t in page
        ]
        return PaginatedTasksResponse(
            dataset_id=ds_id,
            total=len(filtered),
            limit=limit,
            offset=offset,
            items=items,
            facets=facets,
        )

    @application.get(
        "/api/datasets/{dataset_id}/tasks/{task_id}",
        response_model=TaskDetailResponse,
        tags=["datasets"],
    )
    def get_dataset_task_detail(dataset_id: str, task_id: str) -> TaskDetailResponse:
        """Retrieve full task metadata, dual-solver traces, and complexity metrics."""
        ds_id = _validate_safe_id(dataset_id)
        tid = _validate_safe_id(task_id)
        _, ds_path, raw = _get_dataset_entry(ds_id)
        all_tasks = load_benchmark_tasks(ds_path)
        found = next((t for t in all_tasks if t.task_id == tid), None)
        if found is None:
            raise HTTPException(status_code=404, detail=f"Task {tid!r} not found.")
        sc_entry = (raw.get("scene_map") or {}).get(found.scene_id, {})
        svg_rel = sc_entry.get("diagram_svg")
        svg_url = f"/api/datasets/{ds_id}/files/{svg_rel}" if svg_rel else None
        return TaskDetailResponse(
            dataset_id=ds_id,
            task_id=found.task_id,
            scene_id=found.scene_id,
            seed=found.seed,
            question_family=found.question_family,
            question_spec=found.question_spec,
            question=found.question,
            image_url=f"/api/datasets/{ds_id}/files/{found.image_path}",
            svg_url=svg_url,
            answer_type=found.answer_type,
            reference_answer=found.reference_answer,
            scene_difficulty=found.scene_difficulty,
            topology_family=found.topology_family,
            theme=found.theme,
            complexity=found.complexity,
            primary_solver_result=found.primary_solver_result,
            secondary_solver_result=found.secondary_solver_result,
            validation_status=found.validation_status,
            response_format_instructions=found.response_format_instructions,
        )

    @application.get("/api/datasets/{dataset_id}/files/{file_path:path}", tags=["datasets"])
    def serve_dataset_file(dataset_id: str, file_path: str) -> FileResponse:
        """Safely serve an image or SVG diagram restricted to approved dataset directories."""
        _, ds_path, _ = _get_dataset_entry(dataset_id)
        target = resolve_safe_dataset_file(ds_path, file_path)
        media = "image/svg+xml" if target.suffix.lower() == ".svg" else "image/png"
        return FileResponse(
            path=target,
            media_type=media,
            headers={"Cache-Control": "public, max-age=3600"},
        )

    @application.get(
        "/api/experiments",
        response_model=list[ExperimentRecord],
        tags=["experiments"],
    )
    def list_experiments_api(
        include_mock: bool = Query(default=True),
    ) -> list[ExperimentRecord]:
        """List stored evaluation experiments (strictly labeling LIVE vs. MOCK)."""
        return _get_store().list_experiments(include_mock=include_mock)

    @application.get(
        "/api/experiments/{experiment_id}",
        response_model=ExperimentDetailResponse,
        tags=["experiments"],
    )
    def get_experiment_api(experiment_id: str) -> ExperimentDetailResponse:
        """Return persisted experiment configuration and counts (with sanitized paths)."""
        exp_id = _validate_safe_id(experiment_id)
        store = _get_store()
        exp = store.get_experiment(exp_id)
        if exp is None:
            raise HTTPException(status_code=404, detail=f"Experiment {exp_id!r} not found.")
        cfgs = store.get_experiment_configs(exp_id)
        if cfgs is None:
            raise HTTPException(status_code=404, detail=f"Configs for {exp_id!r} not found.")
        sampling_cfg = cfgs[0].model_copy(
            update={"dataset_path": Path(cfgs[0].dataset_path).name}
        )
        return ExperimentDetailResponse(
            experiment=exp,
            sampling_config=sampling_cfg,
            task_count=len(store.get_selected_tasks(exp_id)),
            pair_count=len(store.get_selected_pairs(exp_id)),
        )

    @application.get(
        "/api/experiments/{experiment_id}/metrics",
        response_model=ExperimentAnalyticsReport,
        tags=["experiments"],
    )
    def get_experiment_metrics_api(experiment_id: str) -> ExperimentAnalyticsReport:
        """Compute and return grouped research analytics for an experiment."""
        exp_id = _validate_safe_id(experiment_id)
        store = _get_store()
        exp = store.get_experiment(exp_id)
        if exp is None:
            raise HTTPException(status_code=404, detail=f"Experiment {exp_id!r} not found.")
        cfgs = store.get_experiment_configs(exp_id)
        if cfgs is None:
            raise HTTPException(status_code=404, detail=f"Configs for {exp_id!r} not found.")
        sanitized_cfg = cfgs[0].model_copy(
            update={"dataset_path": Path(cfgs[0].dataset_path).name}
        )
        return compute_experiment_analytics(
            experiment=exp,
            sampling_config=sanitized_cfg,
            selected_tasks=store.get_selected_tasks(exp_id),
            outcomes=store.get_outcomes(exp_id),
            pairs=store.get_selected_pairs(exp_id),
        )

    @application.get(
        "/api/experiments/{experiment_id}/failures",
        response_model=list[FailureCaseRecord],
        tags=["experiments"],
    )
    def get_experiment_failures_api(experiment_id: str) -> list[FailureCaseRecord]:
        """Return representative deterministic failure classifications for an experiment."""
        report = get_experiment_metrics_api(experiment_id)
        return report.representative_failures

    @application.get("/api/reports/{experiment_id}/download/{filename}", tags=["reports"])
    def download_experiment_report_file(experiment_id: str, filename: str) -> Response:
        """Generate and serve a whitelisted CSV, JSON, or Markdown report artifact."""
        exp_id = _validate_safe_id(experiment_id)
        safe_name = validate_allowed_report_filename(filename)
        store = _get_store()
        if store.get_experiment(exp_id) is None:
            raise HTTPException(status_code=404, detail=f"Experiment {exp_id!r} not found.")

        with tempfile.TemporaryDirectory() as tmpdir:
            written = generate_experiment_report(
                experiment_id=exp_id,
                store=store,
                output_dir=Path(tmpdir),
            )
            target = next((p for p in written.values() if p.name == safe_name), None)
            if target is None or not target.is_file():
                raise HTTPException(status_code=404, detail=f"Report file {safe_name!r} missing.")
            content = target.read_text(encoding="utf-8")

        media = (
            "application/json"
            if safe_name.endswith(".json")
            else ("text/csv" if safe_name.endswith(".csv") else "text/markdown")
        )
        return Response(
            content=content,
            media_type=media,
            headers={"Content-Disposition": f'attachment; filename="{exp_id}_{safe_name}"'},
        )

    @application.get("/api/pairs", response_model=list[PairCatalogItem], tags=["twins"])
    def list_pairs_api(
        dataset_id: str | None = Query(default=None),
        category: PairCategory | None = Query(default=None),
        limit: int = Query(default=25, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
    ) -> list[PairCatalogItem]:
        """List validated counterfactual twin pairs (Phase 06 compatible list endpoint)."""
        cfg: FlowTraceConfig = application.state.config
        catalog = scan_datasets(cfg.paths.datasets_dir)
        twin_datasets = [
            (ds_id, ds_path)
            for ds_id, (kind, ds_path, _) in catalog.items()
            if kind == "twins" and (dataset_id is None or ds_id == _validate_safe_id(dataset_id))
        ]
        if dataset_id is not None and not twin_datasets:
            raise HTTPException(status_code=404, detail=f"Twin dataset {dataset_id!r} not found.")

        items: list[PairCatalogItem] = []
        for ds_id, ds_path in twin_datasets:
            pairs_path = ds_path / "pairs.jsonl"
            if not pairs_path.is_file():
                continue
            for line in pairs_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                p = CounterfactualPairRecord.model_validate_json(line)
                if category is not None and p.pair_category != category:
                    continue
                items.append(
                    PairCatalogItem(
                        dataset_id=ds_id,
                        pair_id=p.pair_id,
                        original_task_id=p.original_task_id,
                        twin_task_id=p.twin_task_id,
                        question_family=p.question_family.value,
                        scene_difficulty=p.scene_difficulty,
                        topology_family=p.topology_family,
                        pair_category=p.pair_category,
                        intervention_operator=p.intervention_operator.value,
                        target_id=p.target_id,
                        expected_answer_relationship=p.expected_answer_relationship.value,
                        verified_answer_relationship=p.verified_answer_relationship.value,
                        question=p.question,
                        original_reference_answer=p.original_reference_answer,
                        twin_reference_answer=p.twin_reference_answer,
                        original_image_path=p.original_image_path,
                        twin_image_path=p.twin_image_path,
                        mask_path=p.visual_diff.mask_path,
                    )
                )
        return items[offset : offset + limit]

    @application.get("/api/twins/search", response_model=PaginatedTwinsResponse, tags=["twins"])
    def search_twins_api(
        dataset_id: str | None = Query(default=None),
        pair_category: PairCategory | None = Query(default=None),
        intervention_operator: InterventionOperator | None = Query(default=None),
        question_family: QuestionFamily | None = Query(default=None),
        difficulty: int | None = Query(default=None, ge=1, le=5),
        experiment_id: str | None = Query(default=None),
        limit: int = Query(default=12, ge=1, le=50),
        offset: int = Query(default=0, ge=0),
    ) -> PaginatedTwinsResponse:
        """Filtered, paginated Counterfactual Twin Lab endpoint with optional model overlay."""
        cfg: FlowTraceConfig = application.state.config
        catalog = scan_datasets(cfg.paths.datasets_dir)
        twin_entries = [(k_id, p) for k_id, (k, p, _) in catalog.items() if k == "twins"]
        if not twin_entries:
            raise HTTPException(status_code=404, detail="No twin datasets available.")
        if dataset_id is not None:
            ds_id = _validate_safe_id(dataset_id)
            match = next(((k_id, p) for k_id, p in twin_entries if k_id == ds_id), None)
            if match is None:
                raise HTTPException(status_code=404, detail=f"Twin dataset {ds_id!r} not found.")
            target_id, target_path = match
        else:
            target_id, target_path = twin_entries[-1]

        safe_exp = _validate_safe_id(experiment_id) if experiment_id else None
        all_items = build_twin_explorer_items(
            ds_id=target_id,
            ds_path=target_path,
            store=_get_store(),
            experiment_id=safe_exp,
        )
        facets = TwinFacets(
            pair_categories=sorted({it.pair_category.value for it in all_items}),
            intervention_operators=sorted({it.intervention_operator.value for it in all_items}),
            question_families=sorted({it.question_family.value for it in all_items}),
            difficulties=sorted({it.scene_difficulty for it in all_items}),
        )

        filtered = [
            it
            for it in all_items
            if (pair_category is None or it.pair_category == pair_category)
            and (
                intervention_operator is None
                or it.intervention_operator == intervention_operator
            )
            and (question_family is None or it.question_family == question_family)
            and (difficulty is None or it.scene_difficulty == difficulty)
        ]
        return PaginatedTwinsResponse(
            dataset_id=target_id,
            total=len(filtered),
            limit=limit,
            offset=offset,
            items=filtered[offset : offset + limit],
            facets=facets,
        )

    @application.get("/api/twins/random", response_model=TwinPairExplorerItem, tags=["twins"])
    def random_twin_api(
        dataset_id: str | None = Query(default=None),
        pair_category: PairCategory | None = Query(default=None),
        experiment_id: str | None = Query(default=None),
    ) -> TwinPairExplorerItem:
        """Select a random validated twin pair matching filters for demonstration."""
        res = search_twins_api(
            dataset_id=dataset_id,
            pair_category=pair_category,
            intervention_operator=None,
            question_family=None,
            difficulty=None,
            experiment_id=experiment_id,
            limit=50,
            offset=0,
        )
        if not res.items:
            raise HTTPException(status_code=404, detail="No matching counterfactual pairs found.")
        return random.Random().choice(res.items)

    @application.get(
        "/api/validation/mutation",
        response_model=MutationLabResponse,
        tags=["validation"],
    )
    def get_mutation_report_api(
        category: MutationCategory | None = Query(default=None),
    ) -> MutationLabResponse:
        """Return actual Mutation Validation Laboratory results filtered optionally by category."""
        cfg: FlowTraceConfig = application.state.config
        mut_path = cfg.paths.reports_dir / "mutation_report.json"
        if not mut_path.is_file():
            raise HTTPException(status_code=404, detail="Mutation report file not found.")
        report = MutationReport.model_validate_json(mut_path.read_text(encoding="utf-8"))
        if category is not None:
            filtered_cases = [c for c in report.cases if c.category == category]
            report = report.model_copy(update={"cases": filtered_cases})
        return MutationLabResponse(report=report, selected_category=category)

    @application.get("/api/validation/mutation/download", tags=["validation"])
    def download_mutation_report_api() -> Response:
        """Download raw `mutation_report.json`."""
        cfg: FlowTraceConfig = application.state.config
        mut_path = cfg.paths.reports_dir / "mutation_report.json"
        if not mut_path.is_file():
            raise HTTPException(status_code=404, detail="Mutation report file not found.")
        return Response(
            content=mut_path.read_text(encoding="utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="mutation_report.json"'},
        )

    @application.get(
        "/api/playground/scenes",
        response_model=list[PlaygroundSceneItem],
        tags=["playground"],
    )
    def get_playground_scenes_api() -> list[PlaygroundSceneItem]:
        """Return validated sample scenes with toggleable valves/pumps & questions."""
        cfg: FlowTraceConfig = application.state.config
        return list_playground_scenes(scan_datasets(cfg.paths.datasets_dir))

    @application.post(
        "/api/playground/simulate",
        response_model=PlaygroundSimulateResponse,
        tags=["playground"],
    )
    def simulate_playground_api(req: PlaygroundSimulateRequest) -> PlaygroundSimulateResponse:
        """Deterministically toggle one component, re-render SVG, and dual-solve (zero LLMs)."""
        _validate_safe_id(req.dataset_id)
        _validate_safe_id(req.scene_id)
        _validate_safe_id(req.task_id)
        cfg: FlowTraceConfig = application.state.config
        return run_playground_simulation(scan_datasets(cfg.paths.datasets_dir), req)

    dist_override = os.environ.get("FLOWTRACE_FRONTEND_DIST", "").strip()
    dist_dir = (
        Path(dist_override)
        if dist_override
        else Path(__file__).resolve().parents[3] / "frontend" / "dist"
    )
    if dist_dir.is_dir() and (dist_dir / "index.html").is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            application.mount(
                "/assets",
                StaticFiles(directory=str(assets_dir)),
                name="frontend-assets",
            )

        @application.get("/", include_in_schema=False)
        def serve_frontend_index() -> FileResponse:
            return FileResponse(dist_dir / "index.html", media_type="text/html")

        @application.get("/{full_path:path}", include_in_schema=False)
        def serve_frontend_spa(full_path: str) -> FileResponse:
            if full_path.startswith(("api/", "api", "health", "docs", "openapi.json", "redoc")):
                raise HTTPException(status_code=404, detail="Not Found")
            return FileResponse(dist_dir / "index.html", media_type="text/html")

    return application


app = create_app()
