# VoxCode

VoxCode answers questions about a codebase and makes changes to it. You can talk to it or type. Answers come with the code they were based on, and a change is only offered after it has been applied to a copy of your repo and its tests have run. It runs on your machine, works with Ollama out of the box (or any other model you point it at), and can also act as an MCP server for Claude Code, Cursor and similar tools.

[![CI](https://github.com/Nitro-Builds-Yash/voxcode/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Nitro-Builds-Yash/voxcode/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

[Quick start](#quick-start) · [Features](#features) · [Integrations](#integrations) · [How it works](#how-it-works) · [Agent crew](#crew) · [Flow](#flow) · [Map and search](#explore) · [Review](#review) · [Learning](#learning) · [Rust core](#rust-core) · [Docs](docs/) · [Changelog](CHANGELOG.md)

<a id="features"></a>
## What it does

- Takes voice or text. There is a wake word and you can interrupt it while it talks, or just type.
- Searches code by keyword and by meaning, then reranks the results using the call graph and git history.
- Plans, edits, tests and repairs changes in a sandbox with no network. Nothing is written until you accept it, and you can undo it.
- Has an optional Rust core for the slow parts (BM25 is about 157x faster, see [the numbers](#rust-core)).
- Talks to Ollama, Anthropic, OpenAI, Gemini, Groq and OpenRouter.
- Redacts secrets before sending code to a remote model. `LOCAL_ONLY=true` refuses remote models altogether.
- Comes with a [crew](#crew) of agents for research and patches, and [Flow](#flow) for test-first changes.
- Has a small web app: codebase map, search playground, review pages and a command palette, in light and dark.

<a id="quick-start"></a>
## Quick start

```bash
git clone https://github.com/Nitro-Builds-Yash/voxcode && cd voxcode
pip install -e ".[all]"            # server, semantic search, voice, MCP
cp .env.example .env               # pick a provider (Ollama by default, so nothing leaves your machine)
voxcode serve                      # web UI → http://127.0.0.1:8000 · API docs → /docs
```

Open http://127.0.0.1:8000 and press Ctrl/Cmd+K for the command palette.

| Page | What it's for |
|---|---|
| `/` **Ask** | Talk or type to your code: streamed answers, patches, voice and tone |
| `/crew` **Agent crew** | Hand a task to a team of agents and watch them work; `/crew/insights` for outcomes and spend |
| `/flow` **Flow** | A gated, test-first workflow: spec, plan, then red, green and review for each task |
| `/map` **Codebase map** | Explore the call graph, click any function to read and follow it |
| `/search` **Search playground** | Compare keyword, semantic and hybrid search and see why each result ranks |
| `/review` **Reviews** | Annotate and approve plans and patches before they run |

Then talk to a repository from the terminal:

```bash
voxcode index .                                              # incremental; re-run any time
voxcode ask  "how does incremental indexing work?"           # streamed answer with sources
voxcode edit "add a docstring to reciprocal_rank_fusion" --tests
```

<details>
<summary>Turn on the Rust core</summary>

```bash
pip install maturin && pip install ./native
curl -s localhost:8000/health        # → "native": {"installed": true, "active": true, ...}
```
Needs a Rust toolchain ([rustup.rs](https://rustup.rs)). Everything works without it, just slower.
</details>

<details>
<summary>Lighter installs</summary>

| Command | You get |
|---|---|
| `pip install -e .` | Server, indexing, keyword search, every LLM provider. No model downloads. |
| `pip install -e ".[ml]"` | + semantic search and reranking |
| `pip install -e ".[voice]"` | + Whisper speech-to-text, microphone, Piper / pyttsx3 speech |
| `pip install -e ".[wakeword]"` | + “hey vox”-style wake word for hands-free mode |
| `pip install -r requirements/cuda.txt` | Everything, with CUDA PyTorch |
</details>

<details>
<summary>Docker</summary>

```bash
docker pull ghcr.io/nitro-builds-yash/voxcode:latest      # prebuilt image (server + Rust core)
```

```bash
WORKSPACE_DIR=~/code docker compose -f deploy/docker-compose.yml up                          # VoxCode + Redis + Qdrant
WORKSPACE_DIR=~/code docker compose -f deploy/docker-compose.yml --profile observability up  # + Jaeger, Prometheus, Grafana
```
Index projects by their container path, e.g. `/workspace/my-project`. The image includes the Rust core. The microphone and local speech need VoxCode running directly on your machine.
</details>

<a id="integrations"></a>
## Integrations

| Where | How |
|---|---|
| **VS Code** | <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd> to talk, <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>H</kbd> for hands-free, or `@vox` in Chat. The diff opens side by side; say **“accept”**. ([extension](vscode-extension/README.md)) |
| **Claude Desktop · Claude Code · Cursor** | `voxcode mcp --repo .` exposes search, read, references, git history, propose-edit and apply-patch as MCP tools · `voxcode hook install claude` reviews Claude Code plans in VoxCode |
| **Terminal** | `voxcode index · search · ask · edit · crew · eval · swebench` |
| **HTTP / web UI** | REST + SSE streaming + WebSocket voice, and a web app with Ask, Crew, Map, Search and Reviews; see [docs/api.md](docs/api.md) |
| **GitHub** | Apply a change as a new branch or open a pull request directly |

<details>
<summary>MCP config snippet</summary>

```json
{
  "mcpServers": {
    "voxcode": { "command": "voxcode", "args": ["mcp", "--repo", "/path/to/repo"] }
  }
}
```
</details>

<a id="how-it-works"></a>
## How it works

```mermaid
flowchart LR
    V["Voice<br/>VAD · wake word · Whisper"] --> P
    E["VS Code · MCP · CLI · HTTP"] --> P
    P{{"Pipeline<br/>question or change?"}} --> R
    R["Retrieval<br/>BM25 + vectors → RRF → rerank<br/>+ call graph + git history"] --> G
    G["LLM<br/>any provider · tool calling<br/>prompt caching · redaction"] -->|answer| A["Streamed answer<br/>with sources"]
    G -->|change| L["Plan → edit"] --> T["Sandboxed tests<br/>Docker · pytest · cargo"]
    T -->|fail| L
    T -->|pass| D["You decide<br/>accept · branch · PR · undo"]
    R -. Rust core .- N[("voxcode-native")]
```

1. **Speak or type.** Short commands like “undo” are handled instantly; everything else goes to the pipeline.
2. **Retrieve.** Keyword and vector search run in parallel, are fused and reranked, and the best hits pull in their callers, callees and related commits.
3. **Generate.** Context is packed into a token budget, secrets are redacted, and the model streams its answer or uses tools to look around first.
4. **Verify.** A change is planned, written as a diff, checked, tested in a sandbox and repaired until it passes.
5. **You decide.** Accept it into your working tree, a new branch or a pull request. Undo any time.

For bigger jobs, the [agent crew](#crew) splits the same pipeline across specialised agents that research in parallel and check each other's work.

More in [architecture.md](docs/architecture.md).

<a id="crew"></a>
## Agent crew

`voxcode crew "..."` (or the `/crew` page) runs a small team of agents on a task:

```mermaid
flowchart LR
  P[Planner] --> R1[Researcher 1] & R2[Researcher 2] & R3[Researcher 3]
  R1 & R2 & R3 -->|question| W[Writer] --> V[Reviewer<br/>groundedness]
  R1 & R2 & R3 -->|change| C[Coder] --> T[Tester<br/>sandbox] --> V2[Reviewer<br/>rubric]
  V2 -->|issues + failing output| C
```

- The planner breaks the task into questions, and researchers answer them at the same time using search, file and call-graph tools.
- Answers are rewritten if less than 75% of them is grounded in the code that was read. Patches go through the tests and a reviewer's rubric, and come back to the coder with the issues for up to two rounds.
- Every agent's tokens, tool calls and cost are counted against one budget, streamed live and saved so you can replay a run.
- You can pause after planning to edit the research questions, switch between answer and change, add a note, or reject. Runs can be repeated and compared side by side, and the insights page tracks outcomes and spend.

```bash
voxcode crew "how does the review store wait for a decision?" --repo .
voxcode crew "add input validation to the /index route" --mode change --tests
```

<a id="flow"></a>
## Flow

Flow is for changes where you want proof and not just a diff. Give it a request and it works out what "done" means, splits the job into small tasks, and for each task writes a test that must fail first, then the code that makes it pass, then reviews it. Start it with `voxcode flow run "..."` or from the `/flow` page.

```mermaid
flowchart LR
  S[Setup<br/>baseline green] --> B[Brainstorm<br/>approaches, spec] -->|spec gate| P[Plan<br/>small tasks]
  P -->|plan gate| RED[Red<br/>write the test] -->|must fail| GREEN[Green<br/>implement] -->|must pass| RV[Review<br/>vs the spec]
  RV --> RED
  RV -->|all tasks done| F[Final review<br/>full suite] --> D[Patch]
```

The workflow comes from [Superpowers](https://github.com/obra/superpowers): spec first, small tasks, test-driven development, review before moving on. I built it on VoxCode's own pieces and changed four things.

- **The checks are code, not prompts.** Between phases, plain code looks at real results. A plan with placeholders, a task touching too many files or a dependency cycle goes back. A new test that already passes is rejected, and so is one that fails on a syntax error. An implementation that edits the test, or any file outside its task, is rejected. "Done" means the whole suite ran and passed, so the model can't talk its way past a gate.
- **Skills load one phase at a time.** There are eight short skills (63 to 174 tokens each, 957 in total, estimated). Each is only loaded for its own phase, and every run records what it loaded against what loading all of them would have cost.
- **It measures itself.** Every phase reports tokens, time, gates passed or blocked and retries, in the UI and at `/flows/stats`. `voxcode flow eval` runs the same small scenarios through Flow and through the crew with your model and checks the patches against hidden tests. I haven't published numbers because they depend on your model, so run it and see.
- **It isn't tied to one model or tool.** It uses whatever provider VoxCode is set up with. `voxcode flow export --format claude|agents|cursor` writes the skills out for Claude Code, AGENTS.md readers and Cursor, and `voxcode flow check plan plan.json` gives any tool the plan gate as a command (exit code 1 lists what to fix).

Work happens in a scratch copy of your repo, committed task by task. A failed attempt is rolled back, and a blocked run writes nothing to your repository. If you like, you can approve (and edit) the spec and plan before any code is written.

Flow also covers most of the rest of the Superpowers workflow:

- **Brainstorming.** The spec offers two or three approaches with trade-offs and a recommendation. With approval on, you pick one and answer the model's open questions one at a time. Without it, unanswered questions are written down as assumptions and shown in the result.
- **Design and plan documents.** Each finished change includes `docs/flow/specs/<date>-<slug>-design.md` and `docs/flow/plans/<date>-<slug>-plan.md`. Set `FLOW_WRITE_DOCS=false` to skip them.
- **Git worktrees.** `--worktree` builds on a new branch under `.worktrees/` and leaves your checked-out repo alone. When it finishes you choose: merge (tests re-run in the worktree before and in your repo after, and a failure undoes the merge), open a pull request, keep the branch, or discard it (you have to type `discard`).
- **Two-stage review.** Each task is checked against its spec, and the whole change is checked for spec and quality at the end. `--review thorough` checks quality on every task. A blocking review gets one round of fixes. The implementer treats review comments as claims to check, so it can push back with an empty change, but it may not edit tests to get past a review.
- **Debugging.** After two failed attempts a debugging step looks for the root cause. After three, Flow stops and says the plan or design may be wrong instead of patching again. `voxcode flow diagnose RUN` explains where a run stopped or spent its tokens, and `--bundle FILE` writes a copy with no code, diffs or test output that is safe to share.
- **Your own skills.** `voxcode flow skill new NAME --phase red` creates `.voxcode/flow-skills/NAME.md`. A project skill replaces the built-in one for its phase, and `voxcode flow skill lint` checks the name, phase, description, token budget and leftover placeholders.
- **Other agents.** `voxcode flow export --format claude --hook` also adds a `SessionStart` hook that runs `voxcode flow bootstrap` (a short overview, not the skills). The MCP server exposes `flow_skills`, `flow_skill` and `flow_check`.

What it doesn't do: run tasks in parallel with separate agents, report implementer statuses such as `DONE_WITH_CONCERNS` or `NEEDS_CONTEXT`, resume a run from a ledger, or offer Superpowers' browser visual companion. Tasks run one at a time, and a blocked run has to start over.

![Flow session view: phase track, session log, changed files and finish actions](docs/assets/flow-done.png)

![Approving and editing the spec before the plan is written](docs/assets/flow-approval.png)

![A blocked run: the implementation never passed its test, so nothing was written](docs/assets/flow-blocked.png)

```bash
voxcode flow run "add a slugify() helper to textkit" --repo .
voxcode flow run "..." --approve          # pause for you in the web UI
voxcode flow run "..." --worktree         # work on a branch; then: voxcode flow finish RUN merge|pr|keep
voxcode flow diagnose [RUN]               # why it stopped, what it cost
voxcode flow skill new my-red --phase red # a project skill (then: voxcode flow skill lint .voxcode/flow-skills)
voxcode flow skills                       # what each skill costs
voxcode flow eval --modes flow,crew       # compare on examples/flow-evals with your model
```

Flow needs a repository whose test suite runs and passes. That is checked first, before any model call, and if it fails you see the test output. Python tests use the repo's own `.venv` or `venv` interpreter when there is one.

<a id="explore"></a>
## Map and search

Every page shares one app shell with a light and dark theme and a command palette (`Ctrl/Cmd+K`). Type a question and send it to Ask, the crew, search or the map.

The codebase map (`/map`) shows the call graph of your repository, laid out live in the browser with no external libraries. Symbols are sized by how many places call them and clustered by module. Click one to read its code, walk its callers and callees, or hand it to the crew.

The search playground (`/search`) shows keyword, semantic and hybrid results side by side, and *why* each hybrid result ranked where it did: which retrievers found it, each one's share of the fused score, the terms it matched, and how often it's called.

<a id="review"></a>
## Review

Before anything touches your code you can review it in the browser. Select text in a plan to comment on it, delete it or replace it, or comment on any line of a patch, then approve or deny. A denial goes back to the agent as structured feedback, and the next version shows exactly what changed. You can also review by voice: hold <kbd>V</kbd> and talk, or just say "approve".

It works for Claude Code's plans too. One command adds a plan-mode hook, and every plan Claude writes opens here instead of the terminal prompt:

```bash
voxcode hook install claude        # PermissionRequest hook on ExitPlanMode (~/.claude/settings.json)
voxcode review PLAN.md             # annotate any markdown file or .diff; the feedback is printed when you decide
```

| Feature | What it does |
|---|---|
| **Plan review** | Comment, delete, replace; versions v1…vN with a "what changed" diff; overall feedback |
| **Code review** | File tree, line-numbered diff, line comments; approving applies the patch (VoxCode's own edits) |
| **Closed loop** | Deny → the agent re-plans with your notes; approve → VoxCode writes the patch and opens it for code review |
| **Share links** | The review is compressed into the link itself, so nothing is uploaded |
| **Archive** | Every decision is kept at `/review`; approved plans can be saved to an **Obsidian** vault (`OBSIDIAN_VAULT`) |

The review flow was inspired by [Plannotator](https://github.com/backnotprop/plannotator). Full guide: [docs/review.md](docs/review.md).

<a id="learning"></a>
## Learning

Some parts of VoxCode learn from how you use it:

| Feature | What it does | Why it matters |
|---|---|---|
| **Learned ranker** | A pairwise (RankNet-style) learning-to-rank model re-scores search candidates from 13 features (retriever ranks and scores, name/path overlap, test files, call-graph in-degree). It trains itself from your docstrings (inverse cloze task, docstrings hidden from the index) and from every accepted patch. | Search gets better for *your* codebase the more you use it. Saved only if it beats the plain order on held-out queries. |
| **Contextual retrieval** | At index time an LLM writes one sentence per symbol ("validates a refund record before saving…"), indexed with the code for BM25 and embeddings. Cached by file content. | Questions use different words than code; the sentence bridges them. |
| **Model cascade** | Easy lookups go to a small model; hard, open-ended questions go to the main one. Weak or ungrounded small-model answers are regenerated by the main model. | Lower cost and latency without accepting worse answers. |
| **Hallucination check** | Every answer is checked for identifiers and files that don't exist in the code it was given (`quality.groundedness`). | Unsupported names are flagged in VS Code instead of silently trusted. |
| **Answer cache** | Repeated questions return instantly until the index changes; near-duplicates match by embedding. | Zero tokens for the second ask. |
| **Intent model** | Logistic regression on word n-grams decides answer vs. edit vs. tests, falling back to keyword rules when unsure. | "the login is broken when…" is a fix, not small talk. |

```bash
voxcode train-ranker            # train now (docstrings + feedback) and print held-out metrics and weights
voxcode eval --learning         # leave-one-out: does learning from feedback help on this repo?
```

<a id="rust-core"></a>
## Rust core

Measured in CI on a 2-core GitHub runner:

| Task | Python | Rust | Speed-up |
|---|---:|---:|---:|
| BM25 search (4 queries) | 43.2 ms | 0.3 ms | 157x |
| Voice activity detection (60 s) | 16.4 ms | 1.3 ms | 12x |
| Build search index (20k chunks) | 2,029.9 ms | 401.0 ms | 5.1x |
| Scan repository (175 files) | 31.5 ms | 6.3 ms | 5.0x |
| Redact secrets (0.5 MB) | 205.7 ms | 52.5 ms | 3.9x |

The hot paths live in [`native/`](native/) as a PyO3 extension: one abi3 wheel per platform covers Python 3.10+. Parity tests run every function through both the Rust and Python implementations and require identical output, so switching backends never changes a search result. Reproduce the numbers with `python scripts/bench_native.py`.

VoxCode also works on Rust projects: `impl`-aware symbols, a call graph from rust-analyzer (or a built-in resolver for `use`/`crate::`/`Self::` paths), and `cargo test` inside the repair loop.

<a id="benchmarks"></a>
## Benchmarks

| Benchmark | What it checks | Run |
|---|---|---|
| Retrieval | 30 handwritten questions about this repo: code-aware tokens lift recall@5 **0.47 → 0.67** over whitespace BM25 | `voxcode eval` |
| Local semantic model | Same 30 questions, no GPU or embedding model: hybrid BM25 + TF-IDF/SVD lifts MRR **0.49 → 0.53**, recall@5 0.63 → 0.70 over BM25 alone | `voxcode eval` |
| Learned ranker | Leave-one-out over the same questions as feedback: MRR@10 **0.50 → 0.58**, recall@5 0.67 → 0.70 | `voxcode eval --learning` |
| Intent model | 5-fold CV on 264 labelled requests: **67%** vs 57% for keyword rules; it refines the rules and never turns a question into an edit | `pytest tests/unit/test_learning.py` |
| SWE-bench Lite | Does search find the files a real GitHub fix touched? (recall@1/5/10) | `voxcode swebench` |
| Answer quality | An LLM judge grades answers against references (in CI) | `voxcode eval --answers` |
| Rust vs Python | Speed and byte-identical results | `python scripts/bench_native.py` |

<a id="layout"></a>
## Project layout

```text
voxcode/
├── voxcode/              Python package
│   ├── api/              FastAPI routes, auth, SSE/WebSocket streaming
│   ├── agent/            Q&A pipeline, planner, edit loop, tool agent, memory
│   ├── crew/             multi-agent crew: roles, metering, live traces
│   ├── flow/             gated test-first workflow: skills, gates, workspace, evals
│   ├── codebase/         scanner, tree-sitter parser, chunker, indexer, call graphs, git history
│   ├── retrieval/        BM25, embeddings, local TF-IDF/SVD, Qdrant, fusion, reranker
│   ├── generation/       context builder, prompts, streaming LLM providers
│   ├── execution/        diffs, patch apply/undo, test runner, Docker sandbox
│   ├── voice/            STT, VAD + wake word, prosody, commands, TTS
│   ├── learning/         learned ranker, relevance feedback, training
│   ├── review/           plan & patch review, Claude Code hook, archive, Obsidian export
│   ├── integrations/     MCP server, GitHub branches and PRs
│   ├── monitoring/       Prometheus metrics, OpenTelemetry tracing
│   ├── evaluation/       retrieval, SWE-bench and answer-quality benchmarks
│   └── ui/               web app: Ask, Crew, Map, Search, Reviews + shared shell
├── native/               Rust core (PyO3 + maturin)
├── vscode-extension/     VS Code extension (TypeScript)
├── tests/                unit/, integration/ and flow/ (no models or network needed)
├── deploy/               Dockerfile, docker-compose, Prometheus + Grafana
├── docs/                 architecture, API, configuration, review, images, interview guide
├── examples/             a tiny project to try VoxCode on
├── requirements/         pinned install sets (base, CUDA)
└── scripts/              launchers and the native benchmark
```

<a id="development"></a>
## Development

```bash
pip install -e ".[dev]" && pre-commit install
pytest                                     # no models or network needed
ruff check . && ruff format --check . && mypy
cd native && cargo test && cargo clippy    # Rust core
```

CI runs all of this on Python 3.10 and 3.12, builds the Rust core and the VS Code extension, and runs the benchmarks. See [CONTRIBUTING.md](CONTRIBUTING.md) to get started.

<details>
<summary>Security model</summary>

* Runs on `127.0.0.1`; requests from other websites are rejected, so a page in your browser cannot drive VoxCode.
* Requests must be addressed to `localhost` / `127.0.0.1` / `::1` (or a name in `ALLOWED_HOSTS`), which blocks DNS-rebinding attacks.
* `API_TOKEN` requires a token; `ALLOWED_REPO_ROOTS` limits which folders can be indexed or edited.
* Secrets are redacted before code is sent to a remote model; `LOCAL_ONLY=true` refuses remote models entirely.
* Patches only touch files inside the repository, are never written without your accept, and can be undone.
* Sandboxed tests run in Docker with no network, capped memory and CPU, as a non-root user.
</details>

## License

[MIT](LICENSE) © [Athota Yashwanth](https://github.com/Nitro-Builds-Yash)
