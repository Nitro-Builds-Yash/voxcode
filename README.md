<p align="center">
  <img src="docs/assets/hero.svg" alt="VoxCode — talk to your codebase, get answers and tested patches back" width="100%">
</p>

<p align="center">
  <a href="https://github.com/Nitro-Builds-Yash/voxcode/actions/workflows/ci.yml"><img alt="CI" src="https://img.shields.io/github/actions/workflow/status/Nitro-Builds-Yash/voxcode/ci.yml?branch=main&style=for-the-badge&label=CI&logo=githubactions&logoColor=white&labelColor=111010"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-ff2e43?style=for-the-badge&logo=python&logoColor=ff2e43&labelColor=111010">
  <img alt="Rust core" src="https://img.shields.io/badge/core-rust-ff5a3c?style=for-the-badge&logo=rust&logoColor=ff5a3c&labelColor=111010">
  <img alt="MCP server" src="https://img.shields.io/badge/MCP-server-ff7b86?style=for-the-badge&labelColor=111010">
  <a href="https://github.com/Nitro-Builds-Yash/voxcode/pkgs/container/voxcode"><img alt="Docker image" src="https://img.shields.io/badge/ghcr.io-voxcode-f7f4f4?style=for-the-badge&logo=docker&logoColor=f7f4f4&labelColor=111010"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-b3001e?style=for-the-badge&labelColor=111010"></a>
</p>

<h3 align="center">Ask your repository questions out loud. Get answers with sources,<br>or a patch that's already been applied, tested and reviewed in a sandbox.</h3>

<p align="center">
  <a href="#quick-start"><b>Quick start</b></a> &nbsp;•&nbsp;
  <a href="#features"><b>Features</b></a> &nbsp;•&nbsp;
  <a href="#integrations"><b>Integrations</b></a> &nbsp;•&nbsp;
  <a href="#how-it-works"><b>How it works</b></a> &nbsp;•&nbsp;
  <a href="#crew"><b>Agent crew</b></a> &nbsp;•&nbsp;
  <a href="#flow"><b>Flow</b></a> &nbsp;•&nbsp;
  <a href="#explore"><b>Map & search</b></a> &nbsp;•&nbsp;
  <a href="#review"><b>Review</b></a> &nbsp;•&nbsp;
  <a href="#learning"><b>Learning</b></a> &nbsp;•&nbsp;
  <a href="#rust-core"><b>Rust core</b></a> &nbsp;•&nbsp;
  <a href="docs/"><b>Docs</b></a> &nbsp;•&nbsp;
  <a href="CHANGELOG.md"><b>Changelog</b></a>
</p>

<br>

<p align="center">
  <img src="docs/assets/demo.svg" alt="VoxCode in the terminal: index, ask, edit with tests" width="85%">
</p>

<a id="features"></a>
<p align="center"><img src="docs/assets/section-features.svg" alt="Features" width="100%"></p>

<p align="center">
  <img src="docs/assets/features.svg" width="100%" alt="Features: voice-first with wake word and barge-in; code-aware hybrid search with a precise call graph and git history; plan-edit-test-repair patches tested in a network-isolated sandbox; Rust core up to 157x faster; any model from Ollama to Anthropic, OpenAI, Gemini, Groq and OpenRouter; private by default with secret redaction and LOCAL_ONLY mode; a crew of agents you can supervise; an interactive codebase map and search playground; one app with a command palette and light and dark themes.">
</p>

<a id="quick-start"></a>
<p align="center"><img src="docs/assets/section-quick-start.svg" alt="Quick start" width="100%"></p>

```bash
git clone https://github.com/Nitro-Builds-Yash/voxcode && cd voxcode
pip install -e ".[all]"            # server, semantic search, voice, MCP
cp .env.example .env               # pick a provider (Ollama by default, so nothing leaves your machine)
voxcode serve                      # web UI → http://127.0.0.1:8000 · API docs → /docs
```

Open **http://127.0.0.1:8000** and press **Ctrl/⌘ K** for the command palette.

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
<summary><b>⚡ Turn on the Rust core</b></summary>
<br>

```bash
pip install maturin && pip install ./native
curl -s localhost:8000/health        # → "native": {"installed": true, "active": true, ...}
```
Needs a Rust toolchain ([rustup.rs](https://rustup.rs)). Everything works without it, just slower.
</details>

<details>
<summary><b>📦 Lighter installs</b></summary>
<br>

| Command | You get |
|---|---|
| `pip install -e .` | Server, indexing, keyword search, every LLM provider. No model downloads. |
| `pip install -e ".[ml]"` | + semantic search and reranking |
| `pip install -e ".[voice]"` | + Whisper speech-to-text, microphone, Piper / pyttsx3 speech |
| `pip install -e ".[wakeword]"` | + “hey vox”-style wake word for hands-free mode |
| `pip install -r requirements/cuda.txt` | Everything, with CUDA PyTorch |
</details>

<details>
<summary><b>🐳 Docker</b></summary>
<br>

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
<p align="center"><img src="docs/assets/section-integrations.svg" alt="Use it anywhere" width="100%"></p>

| | Where | How |
|:---:|---|---|
| <img src="https://cdn.simpleicons.org/visualstudiocode/007ACC" width="22"> | **VS Code** | <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>V</kbd> to talk, <kbd>Ctrl</kbd>+<kbd>Alt</kbd>+<kbd>H</kbd> for hands-free, or `@vox` in Chat. The diff opens side by side; say **“accept”**. ([extension](vscode-extension/README.md)) |
| <img src="https://cdn.simpleicons.org/anthropic/D97757" width="22"> | **Claude Desktop · Claude Code · Cursor** | `voxcode mcp --repo .` exposes search, read, references, git history, propose-edit and apply-patch as MCP tools · `voxcode hook install claude` reviews Claude Code plans in VoxCode |
| <img src="https://cdn.simpleicons.org/gnubash/4EAA25" width="22"> | **Terminal** | `voxcode index · search · ask · edit · crew · eval · swebench` |
| <img src="https://cdn.simpleicons.org/fastapi/009688" width="22"> | **HTTP / web UI** | REST + SSE streaming + WebSocket voice, and a web app with Ask, Crew, Map, Search and Reviews; see [docs/api.md](docs/api.md) |
| <img src="https://cdn.simpleicons.org/github/white" width="22"> | **GitHub** | Apply a change as a new branch or open a pull request directly |

<details>
<summary><b>MCP config snippet</b></summary>
<br>

```json
{
  "mcpServers": {
    "voxcode": { "command": "voxcode", "args": ["mcp", "--repo", "/path/to/repo"] }
  }
}
```
</details>

<a id="how-it-works"></a>
<p align="center"><img src="docs/assets/section-how-it-works.svg" alt="How it works" width="100%"></p>

<p align="center">
  <img src="docs/assets/pipeline.svg" alt="Speak, understand, retrieve, generate, verify, you decide" width="100%">
</p>

```mermaid
%%{init: {'theme':'base','themeVariables':{'fontFamily':'Unbounded, DM Sans, sans-serif','primaryColor':'#111010','primaryTextColor':'#f7f4f4','primaryBorderColor':'#ff2e43','lineColor':'#ff7b86','secondaryColor':'#1a1011','tertiaryColor':'#070707'}}}%%
flowchart LR
    V["🎙️ Voice<br/>VAD · wake word · Whisper"] --> P
    E["🧩 VS Code · MCP · CLI · HTTP"] --> P
    P{{"Pipeline<br/>question or change?"}} --> R
    R["🔎 Retrieval<br/>BM25 + vectors → RRF → rerank<br/>+ call graph + git history"] --> G
    G["🤖 LLM<br/>any provider · tool calling<br/>prompt caching · redaction"] -->|answer| A["💬 Streamed answer<br/>with sources"]
    G -->|change| L["📝 Plan → edit"] --> T["🧪 Sandboxed tests<br/>Docker · pytest · cargo"]
    T -->|fail| L
    T -->|pass| D["✅ You decide<br/>accept · branch · PR · undo"]
    R -. Rust core .- N[("🦀 voxcode-native")]
```

1. **Speak or type.** Short commands like “undo” are handled instantly; everything else goes to the pipeline.
2. **Retrieve.** Keyword and vector search run in parallel, are fused and reranked, and the best hits pull in their callers, callees and related commits.
3. **Generate.** Context is packed into a token budget, secrets are redacted, and the model streams its answer or uses tools to look around first.
4. **Verify.** A change is planned, written as a diff, checked, tested in a sandbox and repaired until it passes.
5. **You decide.** Accept it into your working tree, a new branch or a pull request. Undo any time.

For bigger jobs, the [agent crew](#crew) splits the same pipeline across specialised agents that research in parallel and check each other's work.

More in [architecture.md](docs/architecture.md).

<a id="crew"></a>
<p align="center"><img src="docs/assets/section-crew.svg" alt="Agent crew" width="100%"></p>

One command, six specialised agents. `voxcode crew "…"` (or the `/crew` page) runs a small team on the task:

```mermaid
flowchart LR
  P[🧭 Planner] --> R1[🔎 Researcher 1] & R2[🔎 Researcher 2] & R3[🔎 Researcher 3]
  R1 & R2 & R3 -->|question| W[✍️ Writer] --> V[⚖️ Reviewer<br/>groundedness]
  R1 & R2 & R3 -->|change| C[🛠 Coder] --> T[🧪 Tester<br/>sandbox] --> V2[⚖️ Reviewer<br/>rubric]
  V2 -->|issues + failing output| C
```

- **Parallel research.** The planner breaks the task into questions; researchers answer them at the same time with search, file and call-graph tools.
- **Checked output.** Answers are re-written if under 75% grounded in the code that was read. Patches go through the tests and a reviewer's rubric, and come back to the coder with the issues for up to two rounds.
- **Fully observable.** Every agent's tokens, tool calls and cost are metered under one budget, streamed live and saved for replay.
- **You stay in charge.** Optionally pause after planning to edit the research questions, flip answer ↔ change, add a note, or reject. Re-run any task, compare two runs side by side, and track outcomes and spend on the insights page.

<p align="center"><img src="docs/assets/crew-patch.png" alt="Crew page: a patch approved by the reviewer, a timeline of six agents, and each agent's tool calls" width="100%"></p>

<table><tr>
<td width="50%"><img src="docs/assets/crew-approve.png" alt="Approving and editing the crew's plan before it runs"><p align="center"><sub>Approve or edit the plan before the crew starts</sub></p></td>
<td width="50%"><img src="docs/assets/crew-insights.png" alt="Crew insights: outcomes, tokens per run and per role"><p align="center"><sub>Insights: outcomes, approval rate, where the tokens go</sub></p></td>
</tr></table>

```bash
voxcode crew "how does the review store wait for a decision?" --repo .
voxcode crew "add input validation to the /index route" --mode change --tests
```

<a id="flow"></a>
<p align="center"><img src="docs/assets/section-flow.svg" alt="Gated workflow" width="100%"></p>

Flow turns a request into a change the way a careful engineer would: agree what "done" means, plan small tasks, write a failing test, make it pass, review. Run it with `voxcode flow run "…"` or on the `/flow` page.

```mermaid
flowchart LR
  S[Setup<br/>baseline green] --> B[Brainstorm<br/>approaches, spec] -->|spec gate| P[Plan<br/>small tasks]
  P -->|plan gate| RED[Red<br/>write the test] -->|must fail| GREEN[Green<br/>implement] -->|must pass| RV[Review<br/>vs the spec]
  RV --> RED
  RV -->|all tasks done| F[Final review<br/>full suite] --> D[Patch]
```

It follows the workflow popularised by [Superpowers](https://github.com/obra/superpowers) (spec first, small tasks, test-driven development, review before moving on), built on VoxCode's own pieces and changed in four ways:

- **Gates are code, not prompts.** Between phases, plain code checks real results: a plan with placeholders, too many files per task or a dependency cycle is sent back; a new test that already passes is rejected; a test that fails with a syntax error is rejected; an implementation that edits the test, or any file outside the task, is rejected; "done" means the full suite ran and passed. A model cannot talk its way past a gate.
- **Skills load one phase at a time.** Eight short skills (63 to 174 tokens each, 957 together, estimated) are loaded only into the calls of their own phase instead of sitting in every prompt. Each run records what it loaded against what loading everything would have cost.
- **Measured.** Every phase reports its tokens, skill tokens, time, gates passed or blocked and retries (shown in the UI and at `/flows/stats`). `voxcode flow eval` runs the same small scenarios through Flow and through the crew with your model and judges the patches with hidden tests. It ships no numbers: run it and read your own.
- **Any model, any agent.** It uses whatever provider VoxCode is configured with (OpenAI-compatible APIs, local models, Ollama). `voxcode flow export --format claude|agents|cursor` writes the same skills for Claude Code, AGENTS.md readers and Cursor, and `voxcode flow check plan plan.json` gives any harness the plan gate as a command (exit code 1 lists what to fix).

Work happens in a scratch copy of your repo, committed task by task, so a failed attempt is rolled back and a blocked flow writes nothing to your repository. You can optionally approve (and edit) the spec and the plan before any code is written.

**The rest of the Superpowers workflow**

- **Brainstorm like a design review.** The spec offers two or three approaches with trade-offs and a recommendation (one approach needs a stated reason). With approval on you pick one and answer the model's open questions one at a time; without it, unanswered questions are recorded as assumptions and shown in the result.
- **Design and plan documents.** Each finished change includes `docs/flow/specs/<date>-<slug>-design.md` and `docs/flow/plans/<date>-<slug>-plan.md` (turn off with `FLOW_WRITE_DOCS=false`).
- **A git worktree per flow.** `--worktree` builds on a new branch in `.worktrees/` and leaves your checked-out repo untouched. When it is done you choose: **merge** (tests re-run in the worktree before and in your repo after; a failure undoes the merge), **open a pull request**, **keep** the branch, or **discard** it (only after typing the word `discard`).
- **Two-stage review with fixes.** Each task is checked against its spec; the whole change is checked for spec and quality at the end (`--review thorough` also checks quality on every task). A blocking review gets one fix round. The implementer treats issues as claims to verify: it may push back with an empty change and the reviewer then re-weighs, and it may not edit tests to make a review pass.
- **Systematic debugging.** After two failed attempts a debugging step finds the root cause first. After three, Flow stops and says the plan or the design may be wrong, instead of patching again. `voxcode flow diagnose RUN` explains where a run stopped or spent its tokens, and `--bundle FILE` writes a copy with no code, diffs or test output to share.
- **Your own skills.** `voxcode flow skill new NAME --phase red` creates `.voxcode/flow-skills/NAME.md`; a project skill replaces the built-in one for its phase, and `voxcode flow skill lint` checks name, phase, description, a token budget and leftover placeholders.
- **Hooks and tools for other agents.** `voxcode flow export --format claude --hook` also adds a `SessionStart` hook that runs `voxcode flow bootstrap` (a short overview, not the skills). The MCP server exposes `flow_skills`, `flow_skill` and `flow_check`.

**Not included:** running tasks in parallel with separate agents, implementer statuses such as `DONE_WITH_CONCERNS` or `NEEDS_CONTEXT`, a resumable run ledger, and Superpowers' browser visual companion. Flow runs tasks one at a time, and a blocked run starts over.

<p align="center"><img src="docs/assets/flow-done.png" alt="Flow page: a finished run with the phase steps, gate log, tasks and cost by phase" width="100%"></p>

<table><tr>
<td width="50%"><img src="docs/assets/flow-approval.png" alt="Approving and editing the spec before the plan is written"><p align="center"><sub>Approve or edit the spec and plan</sub></p></td>
<td width="50%"><img src="docs/assets/flow-blocked.png" alt="A blocked flow: the implementation never passed its test, so nothing was written"><p align="center"><sub>A blocked flow writes nothing to your repo</sub></p></td>
</tr></table>

```bash
voxcode flow run "add a slugify() helper to textkit" --repo .
voxcode flow run "..." --approve          # pause for you in the web UI
voxcode flow run "..." --worktree         # work on a branch; then: voxcode flow finish RUN merge|pr|keep
voxcode flow diagnose [RUN]               # why it stopped, what it cost
voxcode flow skill new my-red --phase red # a project skill (then: voxcode flow skill lint .voxcode/flow-skills)
voxcode flow skills                       # what each skill costs
voxcode flow eval --modes flow,crew       # compare on examples/flow-evals with your model
```

Flow needs a repository with a runnable test suite that passes to start. That is checked first, before any model call, and a failure shows the test output. Python tests run with the repo's own `.venv` or `venv` interpreter when there is one.

<a id="explore"></a>
<p align="center"><img src="docs/assets/section-explore.svg" alt="See your code" width="100%"></p>

Every page shares one app shell with a light/dark theme and a **command palette** (`Ctrl/⌘ K`). Type a question and send it to Ask, the crew, search or the map.

**Codebase map** (`/map`). The call graph of your repository, laid out live in the browser with no external libraries. Symbols are sized by how many places call them and clustered by module. Click one to read its code, walk its callers and callees, or hand it to the crew.

<p align="center"><img src="docs/assets/codebase-map.png" alt="Codebase map: an interactive call graph clustered by module" width="100%"></p>

**Search playground** (`/search`). See keyword, semantic and hybrid results side by side, and *why* each hybrid result ranked where it did: which retrievers found it, each one's share of the fused score, the terms it matched, and how often it's called.

<p align="center"><img src="docs/assets/search-playground.png" alt="Search playground: BM25, semantic and hybrid results with ranking explanations" width="100%"></p>

<a id="review"></a>
<p align="center"><img src="docs/assets/section-review.svg" alt="Review before it runs" width="100%"></p>

Before anything touches your code, you review it in the browser: **select text in a plan to comment on it, delete it or replace it, comment on any line of a patch**, then approve or deny. A denial goes back to the agent as structured feedback, and the next version shows exactly what changed. You can also review **by voice**: hold <kbd>V</kbd> and talk, or just say *"approve"*.

<p align="center"><img src="docs/assets/review-plan.png" alt="Annotating a plan: a replacement and a comment, plus overall feedback" width="100%"></p>

It works for **Claude Code's plans too**. One command adds a plan-mode hook, and every plan Claude writes opens here instead of the terminal prompt:

```bash
voxcode hook install claude        # PermissionRequest hook on ExitPlanMode (~/.claude/settings.json)
voxcode review PLAN.md             # annotate any markdown file or .diff; the feedback is printed when you decide
```

| | |
|---|---|
| 📝 **Plan review** | Comment, delete, replace; versions v1…vN with a "what changed" diff; overall feedback |
| 🧾 **Code review** | File tree, line-numbered diff, line comments; approving applies the patch (VoxCode's own edits) |
| 🔁 **Closed loop** | Deny → the agent re-plans with your notes; approve → VoxCode writes the patch and opens it for code review |
| 🔗 **Share links** | The review is compressed into the link itself, so nothing is uploaded |
| 🗂 **Archive** | Every decision is kept at `/review`; approved plans can be saved to an **Obsidian** vault (`OBSIDIAN_VAULT`) |

<details>
<summary><b>Code review screen</b></summary>
<br>
<p align="center"><img src="docs/assets/review-diff.png" alt="Reviewing a patch with a line comment" width="100%"></p>
</details>

The review flow was inspired by [Plannotator](https://github.com/backnotprop/plannotator). Full guide: [docs/review.md](docs/review.md).

<a id="learning"></a>
<p align="center"><img src="docs/assets/section-learning.svg" alt="It learns from you" width="100%"></p>

VoxCode is a small ML system, not just a prompt around an LLM:

| | What it does | Why it matters |
|---|---|---|
| 🧠 **Learned ranker** | A pairwise (RankNet-style) learning-to-rank model re-scores search candidates from 13 features (retriever ranks and scores, name/path overlap, test files, call-graph in-degree). It trains itself from your docstrings (inverse cloze task, docstrings hidden from the index) and from every accepted patch and 👍. | Search gets better for *your* codebase the more you use it. Saved only if it beats the plain order on held-out queries. |
| 🧩 **Contextual retrieval** | At index time an LLM writes one sentence per symbol ("validates a refund record before saving…"), indexed with the code for BM25 and embeddings. Cached by file content. | Questions use different words than code; the sentence bridges them. |
| 🪜 **Model cascade** | Easy lookups go to a small model; hard, open-ended questions go to the main one. Weak or ungrounded small-model answers are regenerated by the main model. | Lower cost and latency without accepting worse answers. |
| 🔍 **Hallucination check** | Every answer is checked for identifiers and files that don't exist in the code it was given (`quality.groundedness`). | Unsupported names are flagged in VS Code instead of silently trusted. |
| ⚡ **Answer cache** | Repeated questions return instantly until the index changes; near-duplicates match by embedding. | Zero tokens for the second ask. |
| 🎯 **Intent model** | Logistic regression on word n-grams decides answer vs. edit vs. tests, falling back to keyword rules when unsure. | "the login is broken when…" is a fix, not small talk. |

```bash
voxcode train-ranker            # train now (docstrings + feedback) and print held-out metrics and weights
voxcode eval --learning         # leave-one-out: does learning from feedback help on this repo?
```

<a id="rust-core"></a>
<p align="center"><img src="docs/assets/section-rust-core.svg" alt="Rust core" width="100%"></p>

<p align="center">
  <img src="docs/assets/rust-bench.svg" alt="Rust core speed-ups over pure Python" width="85%">
</p>

The hot paths live in [`native/`](native/) as a PyO3 extension: one abi3 wheel per platform covers Python 3.10+. Parity tests run every function through both the Rust and Python implementations and require identical output, so switching backends never changes a search result. Reproduce the numbers with `python scripts/bench_native.py`.

VoxCode also works **on** Rust projects: `impl`-aware symbols, a call graph from rust-analyzer (or a built-in resolver for `use`/`crate::`/`Self::` paths), and `cargo test` inside the repair loop.

<a id="benchmarks"></a>
<p align="center"><img src="docs/assets/section-benchmarks.svg" alt="Measured, not guessed" width="100%"></p>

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
<p align="center"><img src="docs/assets/section-layout.svg" alt="Project layout" width="100%"></p>

```text
voxcode/
├── voxcode/              🐍 Python package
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
├── native/               🦀 Rust core (PyO3 + maturin)
├── vscode-extension/     🧩 VS Code extension (TypeScript)
├── tests/                ✅ unit/ and integration/ (no models or network needed)
├── deploy/               🐳 Dockerfile, docker-compose, Prometheus + Grafana
├── docs/                 📚 architecture, API, configuration, images
├── examples/             a tiny project to try VoxCode on
├── requirements/         pinned install sets (base, CUDA)
└── scripts/              launchers and the native benchmark
```

<a id="development"></a>
<p align="center"><img src="docs/assets/section-development.svg" alt="Development" width="100%"></p>

```bash
pip install -e ".[dev]" && pre-commit install
pytest                                     # no models or network needed
ruff check . && ruff format --check . && mypy
cd native && cargo test && cargo clippy    # Rust core
```

CI runs all of this on Python 3.10 and 3.12, builds the Rust core and the VS Code extension, and runs the benchmarks. See [CONTRIBUTING.md](CONTRIBUTING.md) to get started.

<details>
<summary><b>🔒 Security model</b></summary>
<br>

* Runs on `127.0.0.1`; requests from other websites are rejected, so a page in your browser cannot drive VoxCode.
* Requests must be addressed to `localhost` / `127.0.0.1` / `::1` (or a name in `ALLOWED_HOSTS`), which blocks DNS-rebinding attacks.
* `API_TOKEN` requires a token; `ALLOWED_REPO_ROOTS` limits which folders can be indexed or edited.
* Secrets are redacted before code is sent to a remote model; `LOCAL_ONLY=true` refuses remote models entirely.
* Patches only touch files inside the repository, are never written without your accept, and can be undone.
* Sandboxed tests run in Docker with no network, capped memory and CPU, as a non-root user.
</details>

<p align="center">
  <br>
  <b>If VoxCode saves you a context switch, a ⭐ helps others find it.</b>
  <br><br>
  <a href="LICENSE">MIT</a> © <a href="https://github.com/Nitro-Builds-Yash">Athota Yashwanth</a>
</p>
