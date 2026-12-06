# AGENTS.md — Persistent Engineering Rules for FlowTrace AI

These rules apply to all coding sessions and automated contributors working on FlowTrace AI.

## Project Mission & Scope
- **Project**: FlowTrace AI (*Seeing is not understanding.*)
- **Track**: Innodata AI Hackathon — Track 2: Visual Problem & Model Evaluation
- **Core Principle**: FlowTrace is an automated, reproducible visual reasoning benchmark for simplified industrial connectivity reasoning—not a certified industrial control or hydraulic simulation system.
- **Ground Truth Independence**: Never depend on an LLM to establish ground truth. Answers must be deterministically computed and independently verifiable.
- **No Leakage**: Never expose reference answers, internal scene graphs, or solver outputs through images, filenames, questions, or model-facing metadata.

## Engineering Standards
1. **Typed & Modular Python**: Write modular, maintainable, explicitly typed Python (Python >= 3.11) with clear interfaces between modules.
2. **Deterministic Seeding**: Use deterministic seeded random generation (`flowtrace.seed`). Avoid global mutable RNG state (`random.seed(...)` or `np.random.seed(...)` globally).
3. **Filesystem Portability**: Always use `pathlib.Path` for filesystem operations. Support both Windows and Linux development environments.
4. **Reproducible Containers**: Keep Docker execution deterministic and reproducible.
5. **Secrets Hygiene**: Keep API keys outside source control (`.env` is gitignored). Never print, log, or serialize secret credentials.
6. **Provenance**: Preserve experimental provenance (seeds, schema versions, config snapshots, timestamps, model identifiers).
7. **Explicit Error Handling**: Use meaningful exceptions and explicit validation. Never silently swallow errors.
8. **Scientific Integrity**:
   - Never fabricate benchmark results.
   - Never present mock provider results as real frontier model findings.
   - Never hardcode answers to generated benchmark questions.
   - Never claim a test or command passed unless it was actually executed successfully in the current session.
9. **Simplicity & Focus**: Avoid unnecessary abstractions, overengineering, or meaningless placeholder files for unimplemented future phases.
10. **Documentation Honesty**: Document technical limitations and clearly distinguish implemented features from planned roadmap items.
11. **Workspace Safety**: Do not delete unrelated workspace files (e.g., `.agent/`). Do not push to a remote repository without explicit user authorization.
