# FlowTrace AI — Known Limitations & Scope Boundaries

1. **Simplified Connectivity vs. Physical Hydraulics**:
   - FlowTrace evaluates deterministic directed graph connectivity and discrete component states (`open`/`closed`, `on`/`off`, `active`/`blocked`, `empty`/`full`/`isolated`/`fault`). It is **not** a certified industrial P&ID control standard or physical fluid-dynamics simulator (no pressure drop, head loss, flow rate, valve Kv/Cv, or thermodynamics).
2. **Difficulty & Complexity Metrics Are Structural Proxies**:
   - Structural levels `L1`–`L5` and `TaskComplexityMetadata` (path length, branch count, distractor count, cycle flag) are deterministic graph proxies rather than empirically calibrated human or cognitive difficulty norms.
3. **Limited Live Frontier Sample Size**:
   - Genuine live evaluation currently covers the authorized 5-task Stage A smoke run on `gemini-3.5-flash-lite` (`exp_708d813ce451`, `4/5 = 80.0%`). Do not extrapolate broad model-ranking conclusions from `n=5`. Larger Stage B (`20` matched image vs. text tasks) and Stage C (`15` counterfactual twin pairs) evaluations await explicit user authorization.
   - Anthropic evaluation (`claude-sonnet-4-20250514`, `exp_58b2a390dff0`) was blocked by HTTP `403 PermissionDeniedError` on the configured token, and `OPENAI_API_KEY` is unset.
4. **Environment Limitations Observed During Verification**:
   - **Docker Daemon**: `docker compose config --no-interpolate` validated cleanly, whereas `docker compose build` and `docker compose up` could not execute on this Windows host because the Docker Desktop Linux engine pipe (`//./pipe/dockerDesktopLinuxEngine`) was not running.
   - **Browser DOM Screenshots**: Chrome remote debugging (`DevToolsActivePort`) was unavailable in this build environment, so automated headless browser screenshot capture could not run (`submission/screenshots/` documents this honestly alongside generated diagram samples and twin masks).
5. **Cross-Platform Rasterizer Antialiasing**:
   - Exact task JSON, graph geometry, SVG XML, and dual-solver reference answers are deterministic bit-for-bit across Windows and Linux (`resvg-py` + Pillow). Minor sub-pixel font rasterization deltas may occur between host OS font stacks and Linux container `fonts-dejavu-core` when comparing raw PNG pixel hashes across OS boundaries.
6. **Exposed Key Hygiene Notice**:
   - External API keys pasted into interactive sessions or logs must be treated as exposed and rotated in the provider console before public deployment. `.env` is excluded from Git and Docker contexts.
