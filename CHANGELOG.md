# Changelog

All notable changes to VoxCode. Versions follow [Semantic Versioning](https://semver.org).

## [0.12.0] Module layout

### Changed
- Packages that held a single module of the same name are now plain modules, and the two data classes share one module. Behaviour is unchanged, but import paths moved, so code that imports VoxCode modules directly needs the new names:

  | Before | After |
  | --- | --- |
  | `voxcode.models.code_chunk`, `voxcode.models.retrieval_result` | `voxcode.models` |
  | `voxcode.agent.coder.coder` | `voxcode.agent.coder` |
  | `voxcode.agent.reviewer.reviewer` | `voxcode.agent.reviewer` |
  | `voxcode.codebase.chunker.chunker` | `voxcode.codebase.chunker` |
  | `voxcode.codebase.watcher.watcher` | `voxcode.codebase.watcher` |
  | `voxcode.execution.diff.diff_utils` | `voxcode.execution.diff_utils` |
  | `voxcode.execution.patch.patch_service` | `voxcode.execution.patch_service` |
  | `voxcode.execution.testing.test_runner`, `.docker_sandbox` | `voxcode.execution.test_runner`, `.docker_sandbox` |
  | `voxcode.retrieval.rerank.reranker` | `voxcode.retrieval.reranker` |
  | `voxcode.voice.stt.whisper_service` | `voxcode.voice.stt` |
  | `voxcode.voice.tts.tts_service` | `voxcode.voice.tts` |
  | `voxcode.voice.emotion.emotion_analyzer` | `voxcode.voice.emotion` |

- The retrieval benchmark's expected file paths follow the moved files. Its scores shift slightly because it searches this repository's own source.

## [0.11.7] Dependency updates

### Changed
- The release workflow uses current `checkout`, `setup-python`, `setup-node`, `upload-artifact`, `download-artifact` and `action-gh-release`, still pinned to commit SHAs. `upload-artifact` 7, `download-artifact` 8 and `action-gh-release` 3 only run when a `v*` tag is pushed, so they have not run yet.
- The extension builds with TypeScript 7.1 and `@types/node` 26. `@types/vscode` stays on 1.90 because it must not be newer than `engines.vscode`; Dependabot is told to leave it alone.
- The native extension moves from pyo3 0.25 to 0.29. Building it from source now needs Rust 1.83 or newer.
- CI packages the extension with the same pinned `vsce` the release uses, so a problem that would only show up at release time (such as `@types/vscode` newer than `engines.vscode`) fails on the pull request instead.

### Security
- `minimatch` in the release tools is overridden to 11.x, which fixes two moderate advisories (GHSA-g3hv-75wg-m249 and GHSA-c859-jr93-m5j4). `npm audit` reports no vulnerabilities there.

## [0.11.6] Release and CI hardening

### Security
- The release workflow ran `npx --yes @vscode/vsce` and `npx --yes ovsx` while the Marketplace and Open VSX tokens were in the job's environment, so whatever version of those packages was newest on release day would have run with the tokens. They are now installed from a lockfile (`.github/release-tools`, exact versions, integrity hashes, `--ignore-scripts`), and each token is given only to the step that publishes with it.
- Every GitHub Action is pinned to a commit SHA (the tag is kept in a comment) instead of a tag that can be moved.
- `ci.yml` and `release.yml` set `permissions: contents: read` at the top, and the Anthropic key in the `answer-quality` job goes to the eval step only, not to the dependency install.
- `npm ci` runs with `--ignore-scripts` in CI and release.

### Added
- `.github/dependabot.yml` opens a monthly pull request for new Action SHAs and npm updates, so the pins don't go stale. Delete it if you'd rather update by hand.

## [0.11.5] API token fixes

### Security
- With `API_TOKEN` set, the web pages were served to anyone who could reach the port and had the token written into them, so the token protected nothing against another machine or user. Pages now need the token as well: open `/?token=...` once and a `SameSite=Strict` cookie, accepted for pages only, lets later loads through. `voxcode review` and the VS Code extension add the token when they open a page.
- A token containing non-ASCII characters returned a 500 instead of a 401, and headers with non-UTF-8 bytes could raise before the checks ran.
- The server warns at startup when it listens on a non-loopback address with no `API_TOKEN`, or when the token isn't ASCII.

### Fixed
- With `API_TOKEN` set, every request from the web UI went out without the token (the shared script read it before the server injected it), so every call returned 401. It is now read per request.

## [0.11.4] Docker image

### Changed
- The Docker workflow uses current `checkout`, `buildx`, `login`, `metadata` and `build-push` actions, and the image label matches the repository description.
- The image is built on Python 3.12, the newest version CI tests.

## [0.11.3] Windows and version fixes

### Fixed
- Text files and git or test subprocesses now read and write UTF-8 explicitly. On Windows the default is the system code page, so a patch, review note or trace containing non-ASCII text (Hindi, accents, emoji) could raise `UnicodeEncodeError` or be written wrongly, and rewriting `.claude/settings.json` could corrupt non-ASCII entries.
- Patch paths written with backslashes or a drive letter (`..\x`, `C:\x`) are rejected like `../x`, instead of relying on git alone to refuse them on Windows.
- `/health` and the API docs reported 0.11.0. The version now comes from the package, and a test keeps `pyproject.toml`, the package, the extension and the changelog in step.

## [0.11.2] Parser and tooling updates

### Changed
- Symbol parsing works with `tree-sitter-language-pack` 2.x as well as 1.x (2.x returns a `Language` from `get_language` instead of a parser from `get_parser`), so the pin is relaxed to `<3`.
- CI uses current `checkout`, `setup-python` and `setup-node` actions, and the pre-commit hooks are updated (ruff 0.17.8).

### Fixed
- The intent classifier's cache file was written in place, so a request arriving while another process was writing it could crash with `BadZipFile`. It is now written to a private file and renamed, and an unreadable cache is retrained instead of raising.

## [0.11.1] Dependency pin

### Fixed
- `tree-sitter-language-pack` 2.x removed `get_parser`, which broke symbol parsing and failed the type check on a fresh install. It is now pinned below 2 until the code is ported to the new API.

## [0.11.0] Flow, a test-first workflow

Flow takes a request through spec, plan and then red, green and review for each small task, with code (not a prompt) deciding whether each step really happened. It follows the Superpowers workflow. Run it with `voxcode flow run "..."` or from `/flow`.

### Added
- The workflow itself: brainstorm a spec, plan small tasks, then per task write a test that must fail, make it pass, and review it against the spec. A final review covers the whole change and the full suite.
- Gates written as code: spec (a goal and testable criteria), plan (no placeholders, at most 5 files per task and 12 tasks, a test file per task, no dependency cycles), baseline (the existing tests must pass before anything starts), red (the new test must fail, and not with a syntax error), scope (only the task's files, and tests can't be edited while implementing), green (the suite passes) and review.
- A scratch workspace with its own git history. The failing test is committed, a failed implementation is rolled back, and a blocked flow never touches your repository.
- Eight short skills in `voxcode/flow/skills/`, each loaded only into its own phase. Runs record the skill tokens they loaded against the always-on equivalent (estimated).
- Per-phase tokens, time, gates and retries on every run, `/flows/stats` across runs, and `voxcode flow eval`, which runs the scenarios in `examples/flow-evals/` through Flow and the crew with your model and checks the patches with hidden tests.
- `voxcode flow export --format claude|agents|cursor` to write the skills for other coding agents, and `voxcode flow check spec|plan FILE` to run a gate from any tool.
- Approving the spec and plan before building: edit the acceptance criteria, drop tasks, add a note.
- Brainstorming with approaches. The spec needs two or three approaches with trade-offs and a recommendation (or one, with a reason). With approval on you pick one and answer open questions one at a time. Otherwise they are recorded as assumptions.
- Design and plan documents written into the change (`docs/flow/specs/...-design.md`, `docs/flow/plans/...-plan.md`; `FLOW_WRITE_DOCS`).
- Git worktrees (`--worktree`, `isolation: "worktree"`): a `flow/...` branch under `.worktrees/`. Finish by merging (tests re-run before and after, a failing merge is undone, conflicts abort), opening a pull request, keeping the branch, or discarding it (you type `discard`). Also `voxcode flow finish` and `POST /flows/{id}/finish`.
- Two-stage review with a fix loop: spec per task, spec and quality at the end. `FLOW_REVIEW=thorough` checks quality on every task. A blocking review gets `FLOW_REVIEW_FIXES` rounds of fixes, and the implementer can push back but can't edit tests. This adds a `receive-review` skill.
- Debugging discipline: root cause before a fix, and after three failed attempts the run stops and says the plan may be wrong. Also `voxcode flow diagnose`, `GET /flows/{id}/diagnosis` and a scrubbed bundle you can share.
- Project skills in `.voxcode/flow-skills/*.md` that replace built-in ones per phase, and `voxcode flow skill new|lint`.
- `voxcode flow export --format claude --hook` merges a `SessionStart` hook into `.claude/settings.json` without touching anything else in the file. Also `voxcode flow bootstrap` and the MCP tools `flow_skills`, `flow_skill` and `flow_check`.
- API: `POST /flows`, `GET /flows`, `GET /flows/{id}`, `POST /flows/{id}/decision`, `GET /flows/skills`, `GET /flows/stats`. Settings: `FLOW_MAX_TASKS`, `FLOW_MAX_FILES_PER_TASK`, `FLOW_TASK_RETRIES`, `FLOW_REPAIRS`, `FLOW_MAX_TOKENS`, `FLOW_REVIEW`, `FLOW_REVIEW_FIXES`, `FLOW_WRITE_DOCS`.

### Changed
- The web app now uses one neutral palette with Inter and IBM Plex Mono instead of the gradients, glows and display fonts (Unbounded, DM Sans). The Flow page became a session view with a phase track, a collapsible log, per-file diffs and finish actions.
- The README is plain Markdown without banner artwork or a badge wall. Screenshots of the old interface were removed and the Flow ones retaken.
- Traces record per-phase stats (`phases`). A finished flow's patch applies with the existing `POST /crews/{id}/apply`.
- The baseline test run now happens first, so a failing suite costs no tokens and shows its output. Python tests use the repo's own virtualenv. The editor is told which files matter and no longer runs a second model review per attempt. Spec, plan and review parsing accept the shapes models really send (strings, dicts, `"false"`), and an unreadable review blocks instead of approving. Worktree branches no longer pick up linked `node_modules` or `.venv`.

### Not included
Parallel task dispatch, implementer statuses (`DONE_WITH_CONCERNS`, `NEEDS_CONTEXT`), a resumable ledger and a browser visual companion.

## [0.10.1] Red and black redesign

### Changed
- **New look across the web app and README:** a red-and-black theme (signal red on near-black, with a matching light theme) and new type: **Unbounded** for headings, **DM Sans** for text and **IBM Plex Mono** for code.
- The fonts ship with VoxCode (SIL Open Font License, in `voxcode/ui/fonts/`), so the UI looks the same offline.
- README artwork is regenerated with the new palette and fonts, and adds two section banners (Agent crew, See your code) and three feature cards. Badges, the diagram and every screenshot match.
- The README quick start lists every page of the web app.
- The crew page's recent-runs list scrolls instead of growing the page.

## [0.10.0] One app: command palette, codebase map, search playground

### Added
- **App shell.** Every page (Ask, Crew, Search, Map, Reviews) shares one navigation rail, design system and **light/dark theme** (follows the OS until you pick one). It becomes a bottom bar on phones.
- **Command palette** (`Ctrl/⌘ K`). Jump to any page, recent crew run or review, or type a question and send it to Ask, the crew, the search playground or the map.
- **Codebase map** (`/map`). An interactive call graph of the indexed repository: functions and classes sized by how often they're called, clustered and coloured by module, with pan, zoom, drag and search. Click a symbol to read its code, walk its callers and callees, or send it to Ask, the crew or search.
- **Search playground** (`/search`). One query runs through keyword (BM25), semantic and hybrid search side by side, with timings and how much the lists overlap. Each hybrid hit says why it ranked there: which lists found it and at what rank, the keyword vs semantic share of its fused score, the query terms it matched, how many places call it, and any learned-ranker move. Hover a hit to find it in the other lists.
- **Crew: human in the loop.** Tick “Let me approve the plan first” (or send `approve_plan: true`). The crew stops after planning; you can edit, add or remove research questions, switch between answer and change, add a note, then approve or reject.
- **Crew: run again, compare, insights.** Re-run a task with the same options, compare two runs side by side (tokens per agent, duration, cost and the results, with percentage differences), and see `/crew/insights`: outcomes, patch approval rate, average groundedness, tokens per run and where the tokens go by role.
- API: `POST /explore/search`, `GET /explore/graph`, `GET /explore/symbol`, `POST /crews/{id}/plan`, `POST /crews/{id}/rerun`, `GET /crews/stats`.

### Changed
- The Ask page uses the shared ember design; it no longer loads web fonts from Google, so the UI works fully offline.
- The crew page updates token totals live as each agent finishes, instead of only at the end.

## [0.9.0] Agent crew and semantic search without a GPU

### Added
- **Agent crew** (`voxcode crew`, `/crew` page, `/crews` API). A planner splits the task into research questions; up to three researchers investigate them in parallel with code tools; then either a writer drafts a grounded answer that a reviewer checks (revising once if under 75% grounded), or a coder writes a patch, a tester runs the suite against it in a copy of the repo, and a reviewer scores it and sends it back with the issues and test output for up to `CREW_MAX_ROUNDS` rounds. Every call is metered per agent (tokens, tool calls, cost) under a shared token budget, streamed live over SSE and saved, so past runs can be replayed.
- **Crew page.** Live agent lanes with tool calls and results, a Gantt timeline of who worked when, run stats, the answer with its groundedness or the patch with reviewer and test badges, and a one-click Apply.
- **Local semantic search.** When no embedding model is installed, VoxCode now trains a small latent semantic model (sublinear TF-IDF over code-aware tokens + truncated SVD, 128 dimensions) per repository and fuses it with BM25. It trains in under a second, is cached on disk, and needs only scipy. On the 30-question retrieval benchmark: MRR **0.490 → 0.533** (+9%), recall@5 0.633 → 0.700 (measured on this repo at v0.9.0). Set `LOCAL_SEMANTIC=false` to turn it off.

### Changed
- `scipy` is now a core dependency.

## [0.8.2] Audit fixes

From a full re-audit: static analysis (ruff, mypy, Bandit, Vulture, Radon), dependency audit (pip-audit: no known vulnerabilities), coverage, and a manual security review.

### Security
- **DNS rebinding.** With no `API_TOKEN` (the default), a website could point its domain at 127.0.0.1 and send same-origin requests to VoxCode: read and change the config, apply patches and run tests. Requests must now be addressed to localhost, `::1`, `HOST` or a name in the new `ALLOWED_HOSTS` setting, and anything else gets `421`. Docker Compose allows the `voxcode` service name for Prometheus.
- Patches into `.git/` are rejected with a clear message (git already refused them).
- Optional `RERANK_MODEL_REVISION` pins the reranker download. Bandit now reports no medium or high findings: non-security hashes are marked as such, and the two false positives are annotated.

### Fixed
- **`voxcode index` never finished the precise call graph.** The background thread died with the CLI process. CLI commands now build it before exiting, and the server completes any graph left pending.
- **`voxcode ask` / `edit` printed a Python traceback** when the model was unreachable; they now print the error and exit 1.
- `git` subprocesses that could hang now have timeouts.

### Changed
- The CLI is split into one function per command (`main` complexity 42 → small functions) and is now tested (was 0% coverage).
- The VS Code extension README (its Marketplace page) now covers `@vox` chat, hands-free mode, plan review, branch/PR targets and all settings.
- Five settings that were documented nowhere are now in `docs/configuration.md`.

## [0.8.1] Bug fixes

Found by smoke-testing the server, the web UI and the review page in Chrome against an OpenAI-compatible fake model.

### Fixed
- **Search found nothing in small projects.** The Okapi IDF (from `rank_bm25`) is negative for words in more than half the files, so the best matches scored below zero and were dropped; answers then had no code context. BM25 now uses Lucene's IDF, which is never negative, in Python and in the Rust core (`rank-bm25` is no longer a dependency).
- **Questions were routed to edit mode.** The learned intent model sent "explain the add function" and "summarize the readme" to refactor. It now only refines the keyword rules within the same family: a question is never turned into an edit.
- **The first question waited ~30–50 s.** The precise (Jedi) call graph now builds in the background after indexing; search uses name matching until it's ready. Indexing this repo went from 32 s to 0.3 s.
- **The web UI looked frozen while the model worked.** It now streams the answer as it's written and shows the sources it used.
- **Web UI: the mic did nothing without Chrome's online speech service.** It now falls back to VoxCode's local Whisper and says why when recording fails.
- **Web UI: "Read aloud" claimed success when no speech engine was installed, and read a placeholder instead of the answer.** `/voice/speak` now returns 503 with an install hint, and the extension shows it once.
- **Web UI: smaller fixes.** Clearer errors when the model can't be reached ("Can't reach ollama at … Is Ollama running?"), config saves check for errors, Apply hides after use and Undo is offered, the repo path is remembered, diffs render without blank lines, icons are inlined (no CDN, works offline), and there's a favicon.

## [0.8.0] Review before it runs

Inspired by [Plannotator](https://github.com/backnotprop/plannotator).

### Added
- **Browser review for plans and patches** (`/review/<id>`). For plans: select text to comment on it, delete it or replace it, plus a version history with a "what changed" diff. For patches: a file tree and line comments. Approve or deny with structured, quoted feedback.
- **Voice review:** hold `V` to dictate a comment on the selection or overall; say "approve" or "deny, …".
- **Claude Code integration:** `voxcode hook install claude` adds a `PermissionRequest` hook on `ExitPlanMode`. Plans open in VoxCode, and denials go back to Claude as feedback. Revisions in the same session become new versions of the same review.
- **VoxCode's own loop** (`POST /reviews/plan`, plus a VS Code command): plan → feedback → re-plan → approve → patch → code review → apply. Accepted patches also feed the learned ranker.
- `voxcode review FILE` (any markdown, or a diff from a file or stdin), `voxcode reviews`, and an archive page at `/review`.
- Share links that carry the review in the URL fragment (compressed, not uploaded).
- Obsidian export of approved plans (`OBSIDIAN_VAULT`, `OBSIDIAN_FOLDER`).

## [0.7.0] It learns

### Added
- **Learned ranker** (`voxcode/learning/`). A pairwise learning-to-rank model (13 features, numpy, trains in under a second) re-scores fused search candidates. It trains from docstrings (an inverse-cloze task: each docstring becomes a query and is hidden from the index while training) and from relevance feedback. It's saved only when it beats the retrieval order on held-out queries. `voxcode train-ranker`; `voxcode eval --learning` runs the leave-one-out benchmark (MRR@10 0.50 → 0.63 on this repo).
- **Relevance feedback:** `POST /agent/feedback`, plus the `query` field on `/agent/apply`. The ranker retrains automatically after 10 feedback entries. In VS Code, the Chat 👍/👎 buttons send this feedback.
- **Contextual retrieval** (`CONTEXTUAL_CHUNKS=true`): an LLM-written sentence per symbol, indexed with the code and cached by file content.
- **Model cascade** (`CASCADE_MODEL`): easy questions go to a small model; weak or ungrounded answers escalate to the main model.
- **Grounding check** on every answer: `quality.groundedness`, unsupported identifiers and invented file paths. VS Code warns about low groundedness.
- **Answer cache**, scoped to the index version, model and tone; near-duplicate questions match when an embedder is loaded.
- **Learned intent classifier:** logistic regression over word n-grams trained on 240 labelled requests (68% cross-validated accuracy vs. 55% for the keyword rules), with the rules as fallback.
- Metrics `voxcode_answer_cache_hits_total` and `voxcode_cascade_routes_total{tier}`.

### Changed
- README benchmark numbers re-measured on the current repository.
- README artwork builds are now reproducible.

## [0.6.0] Rust

### Added
- **Rust core** (`native/`, optional `voxcode-native` wheel built with PyO3 + maturin). Tokenizer, BM25 search (inverted index), repository scanner, secret redaction and voice activity detection run in Rust with results identical to the Python fallbacks. `NATIVE_ACCEL=off` forces pure Python, and `/health` reports which backend is active.
- **First-class Rust repositories.** Methods attach to their `impl` type; traits, inline modules and `macro_rules!` are indexed.
- **Rust call graph.** Uses rust-analyzer's call hierarchy when it's installed. Otherwise a built-in resolver follows `use` trees, aliases, globs, and `crate::` / `super::` / `Self::` paths, including calls inside macro arguments.
- **Rust tests in the edit loop.** `cargo test` (with `--workspace` for workspaces); panics, compiler errors and failing test names are traced back to source files; tests run offline in a `rust:1-slim` Docker sandbox after `cargo fetch`.
- `scripts/bench_native.py`, a CI job for the Rust core, and release builds of native wheels for Linux, macOS and Windows.

### Changed
- Index format version 2: existing indexes are rebuilt once.
- The Docker sandbox picks an image to match the project (Rust, Go, Node, Python).

## [0.5.0] Agent platform

### Added
- **MCP server** (`voxcode mcp`), so Claude Desktop, Claude Code, Cursor and other MCP clients can search and edit through VoxCode.
- **VS Code `@vox` chat participant**, plan review before edits, and applying a change to a branch or a pull request.
- **Hands-free voice:** voice activity detection, optional wake word, barge-in, and tone read from prosody.
- **Smarter retrieval:** precise Python call graph (Jedi), git-history search, optional query rewriting.
- **Agent:** native tool calling for every provider; plan → edit → test → repair; Docker-sandboxed tests.
- **Privacy and cost:** secret redaction, `LOCAL_ONLY` mode, prompt caching, token and cost tracking.
- **Observability:** per-stage timings, OpenTelemetry traces, and a Grafana dashboard.
- **Evaluation:** `voxcode swebench` (SWE-bench localization), `voxcode eval --answers` (LLM judge), embedding model comparison.

## [0.4.0] and earlier

Hybrid search (BM25 + vectors + reranking + call graph), validated and tested patches with undo, streaming answers, six LLM providers, the VS Code extension, the web UI and the CLI.
