"""Deterministic seeded stratified experiment sampler for Phase 03 & Phase 04 datasets."""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from flowtrace.schemas.counterfactual import (
    CounterfactualPairRecord,
    InterventionOperator,
    PairCategory,
    TwinDatasetManifest,
)
from flowtrace.schemas.evaluation import (
    SamplingConfig,
    SamplingStrategy,
    SelectedTaskEntry,
)
from flowtrace.schemas.question import (
    BenchmarkTaskRecord,
    QuestionFamily,
    TaskDatasetManifest,
)
from flowtrace.schemas.task import AnswerType, ModelFacingTask
from flowtrace.seed import SeedContext

_FORBIDDEN_MODEL_KEYS = frozenset(
    {
        "reference_answer",
        "scene_id",
        "seed",
        "pair_id",
        "pair_category",
        "intervention_operator",
        "expected_answer_relationship",
        "verified_answer_relationship",
        "original_reference_answer",
        "twin_reference_answer",
        "primary_solver_result",
        "secondary_solver_result",
        "question_spec",
    }
)


@dataclass(frozen=True)
class SampledExperimentData:
    """Loaded, stratified, isolated dataset sample ready for experiment execution."""

    dataset_kind: Literal["benchmark", "twins"]
    dataset_id: str
    dataset_checksum: str
    source_dataset_id: str | None
    sampling_config: SamplingConfig
    selected_tasks: list[SelectedTaskEntry]
    model_facing_by_id: dict[str, ModelFacingTask]
    pairs: list[CounterfactualPairRecord]


def _load_model_tasks_checked(path: Path) -> dict[str, ModelFacingTask]:
    if not path.is_file():
        raise FileNotFoundError(f"model_tasks.jsonl not found at {path}")
    out: dict[str, ModelFacingTask] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        raw = json.loads(line)
        leaked = _FORBIDDEN_MODEL_KEYS.intersection(raw.keys())
        if leaked:
            raise ValueError(f"Leakage detected in {path}: forbidden keys {sorted(leaked)}")
        rec = ModelFacingTask.model_validate(raw)
        out[rec.task_id] = rec
    return out


def _stratified_indices(
    strata_keys: list[tuple[object, ...]],
    count: int,
    strategy: SamplingStrategy,
    rng: random.Random,
) -> list[int]:
    """Select `count` indices cleanly via deterministic balanced or proportional stratification."""
    total = len(strata_keys)
    if count >= total:
        chosen = list(range(total))
        rng.shuffle(chosen)
        return chosen

    buckets: dict[tuple[object, ...], list[int]] = {}
    for idx, key in enumerate(strata_keys):
        buckets.setdefault(key, []).append(idx)
    for key in buckets:
        rng.shuffle(buckets[key])

    # Interleave keys across primary stratum dimension (e.g. question_family or pair_category)
    # so small samples (e.g. count=5 across 5 families) cover every primary group first.
    primary_groups: dict[object, list[tuple[object, ...]]] = {}
    for k in sorted(buckets.keys(), key=repr):
        primary_groups.setdefault(k[0], []).append(k)
    sorted_keys: list[tuple[object, ...]] = []
    max_sub = max((len(v) for v in primary_groups.values()), default=0)
    for sub_idx in range(max_sub):
        for p_key in sorted(primary_groups.keys(), key=repr):
            sub_list = primary_groups[p_key]
            if sub_idx < len(sub_list):
                sorted_keys.append(sub_list[sub_idx])
    selected: list[int] = []

    if strategy == SamplingStrategy.PROPORTIONAL:
        # Largest-remainder proportional allocation across non-empty strata
        quotas: dict[tuple[object, ...], int] = {}
        remainders: list[tuple[float, tuple[object, ...]]] = []
        for k in sorted_keys:
            exact = count * (len(buckets[k]) / total)
            base = int(exact)
            quotas[k] = min(base, len(buckets[k]))
            remainders.append((exact - base, k))
        allocated = sum(quotas.values())
        remainders.sort(key=lambda item: (-item[0], repr(item[1])))
        for _, k in remainders:
            if allocated >= count:
                break
            if quotas[k] < len(buckets[k]):
                quotas[k] += 1
                allocated += 1
        for k in sorted_keys:
            selected.extend(buckets[k][: quotas[k]])
        while len(selected) < count:
            for k in sorted_keys:
                used = quotas[k]
                if used < len(buckets[k]):
                    selected.append(buckets[k][used])
                    quotas[k] += 1
                    if len(selected) >= count:
                        break
    else:
        # Balanced round-robin across sorted strata keys
        offsets = dict.fromkeys(sorted_keys, 0)
        while len(selected) < count:
            progressed = False
            for k in sorted_keys:
                pos = offsets[k]
                if pos < len(buckets[k]):
                    selected.append(buckets[k][pos])
                    offsets[k] = pos + 1
                    progressed = True
                    if len(selected) >= count:
                        break
            if not progressed:
                break

    rng.shuffle(selected)
    return selected


def sample_benchmark_tasks(
    dataset_dir: Path,
    *,
    count: int,
    seed: int = 42,
    strategy: SamplingStrategy = SamplingStrategy.BALANCED,
    question_families: list[QuestionFamily] | None = None,
    difficulties: list[int] | None = None,
    topologies: list[str] | None = None,
    answer_types: list[AnswerType] | None = None,
) -> SampledExperimentData:
    """Deterministically sample isolated single benchmark tasks from Phase 03 dataset."""
    manifest_path = dataset_dir / "manifest.json"
    tasks_path = dataset_dir / "tasks.jsonl"
    model_path = dataset_dir / "model_tasks.jsonl"
    if not manifest_path.is_file() or not tasks_path.is_file():
        raise FileNotFoundError(f"Benchmark dataset files missing under {dataset_dir}")

    manifest = TaskDatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    model_map = _load_model_tasks_checked(model_path)
    all_tasks = [
        BenchmarkTaskRecord.model_validate_json(line)
        for line in tasks_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    fam_set = set(question_families or [])
    diff_set = set(difficulties or [])
    topo_set = set(topologies or [])
    ans_set = set(answer_types or [])

    filtered: list[BenchmarkTaskRecord] = []
    seen_ids: set[str] = set()
    for t in all_tasks:
        if t.task_id in seen_ids:
            continue
        if fam_set and t.question_family not in fam_set:
            continue
        if diff_set and t.scene_difficulty not in diff_set:
            continue
        if topo_set and t.topology_family not in topo_set:
            continue
        if ans_set and t.answer_type not in ans_set:
            continue
        if t.task_id not in model_map:
            raise ValueError(f"Task {t.task_id} missing from model_tasks.jsonl")
        seen_ids.add(t.task_id)
        filtered.append(t)

    if not filtered:
        raise ValueError("No benchmark tasks match the specified filters.")

    effective_count = min(count, len(filtered))
    rng = SeedContext(seed).python_rng("benchmark_eval_sampler")
    strata = [(t.question_family.value, t.scene_difficulty) for t in filtered]
    indices = _stratified_indices(strata, effective_count, strategy, rng)

    chosen_tasks = [filtered[i] for i in indices]
    entries: list[SelectedTaskEntry] = []
    for pres_idx, t in enumerate(chosen_tasks):
        entries.append(
            SelectedTaskEntry(
                presentation_index=pres_idx,
                task_id=t.task_id,
                scene_id=t.scene_id,
                pair_id=None,
                pair_role="single",
                question_family=t.question_family,
                scene_difficulty=t.scene_difficulty,
                topology_family=t.topology_family,
                answer_type=t.answer_type,
                reasoning_depth=t.complexity.reasoning_depth,
                branch_count=t.complexity.branch_count,
                pair_category=None,
                intervention_operator=None,
                image_path=t.image_path,
                question=t.question,
                reference_answer=t.reference_answer,
            )
        )

    checksum = manifest.checksums.get("tasks_jsonl_sha256", "") or manifest.dataset_id
    cfg = SamplingConfig(
        dataset_path=dataset_dir.as_posix(),
        dataset_kind="benchmark",
        dataset_id=manifest.dataset_id,
        dataset_checksum=checksum,
        seed=seed,
        count=len(entries),
        strategy=strategy,
        question_families=list(question_families or []),
        difficulties=list(difficulties or []),
        topologies=list(topologies or []),
        answer_types=list(answer_types or []),
        selected_task_ids=[e.task_id for e in entries],
        selected_pair_ids=[],
    )
    return SampledExperimentData(
        dataset_kind="benchmark",
        dataset_id=manifest.dataset_id,
        dataset_checksum=checksum,
        source_dataset_id=manifest.source_scenes_dataset_id,
        sampling_config=cfg,
        selected_tasks=entries,
        model_facing_by_id={e.task_id: model_map[e.task_id] for e in entries},
        pairs=[],
    )


def sample_twin_pairs(
    dataset_dir: Path,
    *,
    pair_count: int,
    seed: int = 42,
    strategy: SamplingStrategy = SamplingStrategy.BALANCED,
    question_families: list[QuestionFamily] | None = None,
    difficulties: list[int] | None = None,
    topologies: list[str] | None = None,
    answer_types: list[AnswerType] | None = None,
    pair_categories: list[PairCategory] | None = None,
    intervention_operators: list[InterventionOperator] | None = None,
) -> SampledExperimentData:
    """Deterministically sample complete twin pairs and randomize task presentation order."""
    manifest_path = dataset_dir / "manifest.json"
    pairs_path = dataset_dir / "pairs.jsonl"
    tasks_path = dataset_dir / "tasks.jsonl"
    model_path = dataset_dir / "model_tasks.jsonl"
    if not manifest_path.is_file() or not pairs_path.is_file() or not tasks_path.is_file():
        raise FileNotFoundError(f"Twin dataset files missing under {dataset_dir}")

    manifest = TwinDatasetManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    model_map = _load_model_tasks_checked(model_path)
    task_map = {
        rec.task_id: rec
        for rec in (
            BenchmarkTaskRecord.model_validate_json(line)
            for line in tasks_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    all_pairs = [
        CounterfactualPairRecord.model_validate_json(line)
        for line in pairs_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    fam_set = set(question_families or [])
    diff_set = set(difficulties or [])
    topo_set = set(topologies or [])
    ans_set = set(answer_types or [])
    cat_set = set(pair_categories or [])
    op_set = set(intervention_operators or [])

    filtered: list[CounterfactualPairRecord] = []
    for p in all_pairs:
        if fam_set and p.question_family not in fam_set:
            continue
        if diff_set and p.scene_difficulty not in diff_set:
            continue
        if topo_set and p.topology_family not in topo_set:
            continue
        if ans_set and p.answer_type not in ans_set:
            continue
        if cat_set and p.pair_category not in cat_set:
            continue
        if op_set and p.intervention_operator not in op_set:
            continue
        if p.original_task_id not in model_map or p.twin_task_id not in model_map:
            raise ValueError(f"Pair {p.pair_id} task missing from model_tasks.jsonl")
        if p.original_task_id not in task_map or p.twin_task_id not in task_map:
            raise ValueError(f"Pair {p.pair_id} task missing from tasks.jsonl")
        filtered.append(p)

    if not filtered:
        raise ValueError("No counterfactual twin pairs match the specified filters.")

    effective_pairs = min(pair_count, len(filtered))
    rng = SeedContext(seed).python_rng("twin_eval_sampler")
    strata = [(p.pair_category.value, p.intervention_operator.value) for p in filtered]
    indices = _stratified_indices(strata, effective_pairs, strategy, rng)
    chosen_pairs = [filtered[i] for i in indices]

    # Collect unique tasks across chosen pairs and randomize presentation order
    raw_entries: dict[str, SelectedTaskEntry] = {}
    for p in chosen_pairs:
        for role, tid, sc_id, img_path, ref_ans in (
            (
                "original",
                p.original_task_id,
                p.original_scene_id,
                p.original_image_path,
                p.original_reference_answer,
            ),
            (
                "twin",
                p.twin_task_id,
                p.twin_scene_id,
                p.twin_image_path,
                p.twin_reference_answer,
            ),
        ):
            if tid in raw_entries:
                continue
            trec = task_map[tid]
            raw_entries[tid] = SelectedTaskEntry(
                presentation_index=0,
                task_id=tid,
                scene_id=sc_id,
                pair_id=p.pair_id,
                pair_role=role,  # type: ignore[arg-type]
                question_family=trec.question_family,
                scene_difficulty=trec.scene_difficulty,
                topology_family=trec.topology_family,
                answer_type=trec.answer_type,
                reasoning_depth=trec.complexity.reasoning_depth,
                branch_count=trec.complexity.branch_count,
                pair_category=p.pair_category,
                intervention_operator=p.intervention_operator,
                image_path=img_path,
                question=trec.question,
                reference_answer=ref_ans,
            )

    shuffled_ids = sorted(raw_entries.keys())
    rng.shuffle(shuffled_ids)
    ordered_entries = [
        raw_entries[tid].model_copy(update={"presentation_index": idx})
        for idx, tid in enumerate(shuffled_ids)
    ]

    checksum = manifest.checksums.get("pairs_jsonl_sha256", "") or manifest.dataset_id
    cfg = SamplingConfig(
        dataset_path=dataset_dir.as_posix(),
        dataset_kind="twins",
        dataset_id=manifest.dataset_id,
        dataset_checksum=checksum,
        seed=seed,
        count=len(chosen_pairs),
        strategy=strategy,
        question_families=list(question_families or []),
        difficulties=list(difficulties or []),
        topologies=list(topologies or []),
        answer_types=list(answer_types or []),
        pair_categories=list(pair_categories or []),
        intervention_operators=list(intervention_operators or []),
        selected_task_ids=[e.task_id for e in ordered_entries],
        selected_pair_ids=[p.pair_id for p in chosen_pairs],
    )
    return SampledExperimentData(
        dataset_kind="twins",
        dataset_id=manifest.dataset_id,
        dataset_checksum=checksum,
        source_dataset_id=manifest.source_tasks_dataset_id,
        sampling_config=cfg,
        selected_tasks=ordered_entries,
        model_facing_by_id={e.task_id: model_map[e.task_id] for e in ordered_entries},
        pairs=chosen_pairs,
    )
