# 🧠 DevMind

**Multi-agent AI system that investigates, plans, codes, and documents — autonomously.**

Give DevMind a task and a GitHub repository. Five specialized agents collaborate to research the codebase, design a solution, implement production-ready code, write real tests, and generate a Pull Request with full documentation.

[![Tests](https://img.shields.io/badge/tests-30%20passed-brightgreen)](#running-tests)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue)]()
[![Powered by](https://img.shields.io/badge/powered%20by-Claude%20Opus-orange)]()
[![License](https://img.shields.io/badge/license-MIT-green)]()

---

## What it does

```
$ devmind run "Add rate limiting to the /api/users endpoint" --repo owner/repo

  🧠 DevMind — Multi-Agent Dev System
  Scout · Planner · Coder · Scribe

  [ORCHESTRATOR] Starting pipeline for: Add rate limiting to the /api/users endpoint
  [ORCHESTRATOR] Phase 1/4 — Scout: investigating repo...
  [SCOUT] Investigating repo: https://github.com/owner/repo
  [SCOUT] Reading 6 key files...
  [SCOUT] Research complete.
  [ORCHESTRATOR] Phase 2/4 — Planner: designing solution...
  [PLANNER] Plan ready: 4 steps, 2 new files, 1 file to modify. Complexity: medium
  [ORCHESTRATOR] Phase 3/4 — Coder: implementing...
  [CODER] Writing middleware/rate_limiter.py...
  [CODER] Writing tests/test_rate_limiter.py...
  [CODER] Done: 2 source files, 1 test file.
  [ORCHESTRATOR] Phase 4/4 — Scribe: documenting...
  [SCRIBE] Documentation complete.
  [ORCHESTRATOR] ✅ Pipeline complete.

  Status:  done
  Time:    47.3s
  Tokens:  8,432
  Files:   2 created/modified
  Tests:   1 test files
```

---

## The 5 agents

```
Task: "Add rate limiting to /api/users"
         │
         ▼
  ┌─────────────────────────────────────────┐
  │         🎯 Orchestrator                  │
  │  Coordinates the pipeline. Decides       │
  │  order, handles errors, tracks state.    │
  └────┬──────┬────────┬──────────┬──────────┘
       │      │        │          │
       ▼      ▼        ▼          ▼
    🔍        📐       💻         📝
  Scout    Planner   Coder      Scribe
  ─────    ───────   ─────      ──────
  Reads    Designs   Writes     Writes
  the      the       the        the PR
  repo     plan      code       body
       │      │        │          │
       └──────┴────────┴──────────┘
                    │
                    ▼
         PR with code + tests + docs
```

### 🔍 Scout — Research agent
Reads the repository structure, key files, and README. Identifies architecture patterns, coding conventions, naming styles, and existing test structure. Produces a detailed findings report that all other agents rely on.

### 📐 Planner — Design agent
Takes Scout's findings and designs a precise implementation plan: which files to create, which to modify, what tests are needed, and estimated complexity. Outputs structured JSON so Coder has an exact spec to follow.

### 💻 Coder — Implementation agent
Implements the code following the Planner's spec and the repo's exact conventions. Writes complete, production-ready files with proper error handling. Writes real tests with real assertions — no stubs, no `assert True`.

### 📝 Scribe — Documentation agent
Writes the Pull Request body, changelog entry, and inline documentation notes. The PR body includes a summary, a list of changes, testing instructions, and any important notes.

### 🎯 Orchestrator — Coordination agent
Runs the pipeline, passes outputs between agents, tracks token usage and timing, handles errors gracefully, and optionally creates the GitHub branch and PR.

---

## Quick start

### Install

```bash
pip install git+https://github.com/cdelhierro5/devmind.git
```

### Set API keys

```bash
export ANTHROPIC_API_KEY=sk-ant-...
export GITHUB_TOKEN=ghp_...
```

### Run

```bash
# Analyze only — no GitHub calls
devmind run "Add input validation to the registration form" \
  --repo owner/repo \
  --dry-run

# Full run — analyzes repo and outputs implementation
devmind run "Add rate limiting to all API endpoints" \
  --repo https://github.com/owner/repo

# Full run + create a real GitHub PR
devmind run "Write tests for the authentication module" \
  --repo owner/repo \
  --create-pr
```

### Python API

```python
from devmind.engine import DevMind

dm = DevMind(
    anthropic_key="sk-ant-...",
    github_token="ghp_...",
)

result = dm.run(
    task="Add input validation to the /api/register endpoint",
    repo="https://github.com/owner/repo",
    create_pr=True,          # Create a real PR
)

print(result.summary())
print(result.plan.summary)

for path, code in result.implementation.files.items():
    print(f"\n--- {path} ---")
    print(code)
```

---

## Architecture

```
devmind/
│
├── devmind/
│   ├── engine.py               # DevMind class — public API
│   ├── models.py               # Shared data models (Plan, Implementation, etc.)
│   ├── cli.py                  # CLI entry point
│   │
│   ├── agents/
│   │   ├── base.py             # BaseAgent — wraps Anthropic API calls
│   │   ├── orchestrator.py     # OrchestratorAgent — runs the pipeline
│   │   ├── scout.py            # ScoutAgent — investigates the repo
│   │   ├── planner.py          # PlannerAgent — designs the solution
│   │   ├── coder.py            # CoderAgent — implements the code
│   │   └── scribe.py           # ScribeAgent — writes PR and docs
│   │
│   └── providers/
│       └── github.py           # GitHub API — fetch context, push files, create PR
│
└── tests/
    └── test_devmind.py         # 30 tests — all run without API keys
```

### Agent communication

Each agent receives the outputs of all previous agents. No agent is isolated:

```
Scout.investigate(task, repo_context)
    → scout_findings: str

Planner.plan(task, scout_findings)
    → plan: Plan

Coder.implement(task, plan, repo_context, scout_findings)
    → implementation: Implementation

Scribe.document(task, plan, implementation, scout_findings)
    → (pr_body: str, docs: str)
```

The `DevMindResult` object accumulates all outputs, messages, and metadata throughout the run.

---

## CLI reference

```
devmind run <task> --repo <repo> [options]

Arguments:
  task                    Natural language description of what to implement

Options:
  --repo, -r              GitHub repo URL or owner/repo format (required)
  --create-pr             Create a real GitHub Pull Request
  --branch                Custom branch name (default: devmind/<task-slug>)
  --dry-run               Skip all GitHub API calls (run agents only)
  --anthropic-key         Anthropic API key (or ANTHROPIC_API_KEY env var)
  --github-token          GitHub token (or GITHUB_TOKEN env var)

devmind agents            List all agents and their roles
devmind --version         Show version
```

---

## Python API reference

```python
from devmind.engine import DevMind
from devmind.models import TaskStatus

dm = DevMind(
    anthropic_key="...",   # or ANTHROPIC_API_KEY env var
    github_token="...",    # or GITHUB_TOKEN env var
)

result = dm.run(
    task="...",            # What to implement
    repo="owner/repo",     # GitHub repo
    create_pr=False,       # Create GitHub PR (default: False)
    branch_name=None,      # Custom branch (auto-generated if None)
    dry_run=False,         # Skip GitHub API calls (default: False)
)

# result fields
result.status              # TaskStatus.DONE / FAILED / PENDING
result.scout_findings      # str — Scout's research report
result.plan                # Plan object
result.plan.summary        # str
result.plan.steps          # list[str]
result.plan.files_to_create  # list[str]
result.plan.files_to_modify  # list[str]
result.plan.estimated_complexity  # "low" | "medium" | "high"
result.implementation      # Implementation object
result.implementation.files  # dict[path, content]
result.implementation.tests  # dict[path, content]
result.pr_body             # str — markdown PR body
result.documentation       # str — documentation notes
result.messages            # list[AgentMessage] — full pipeline log
result.tokens_used         # int — total tokens consumed
result.elapsed_seconds     # float — total run time
result.error               # str — error message if failed
result.summary()           # str — human-readable summary
```

---

## What tasks work well

DevMind performs best on well-scoped, concrete tasks:

**Good tasks:**
```
"Add rate limiting to all API endpoints using Redis"
"Write pytest tests for the UserService class"
"Add input validation to the /api/register endpoint"
"Refactor the database connection to use a connection pool"
"Add logging to all HTTP requests and responses"
"Create a health check endpoint at /health"
"Add pagination to the /api/posts endpoint"
"Extract the email sending logic into a dedicated service class"
```

**Less suitable:**
```
"Redesign the entire architecture"     ← too broad
"Make the app faster"                  ← too vague
"Fix all the bugs"                     ← no specific target
```

The more specific the task, the better the output.

---

## How it handles large repos

For large codebases, Scout reads selectively:
- Top-level directory tree (max 40 files shown)
- Key configuration files: `pyproject.toml`, `requirements.txt`, `package.json`, `Dockerfile`
- CI/CD workflows: `.github/workflows/*.yml`
- README and CONTRIBUTING guides
- Recent commit messages (last 5)

This keeps context focused and avoids token exhaustion on huge monorepos.

---

## Running tests

All 30 tests run without any API keys — they use mocked Anthropic responses.

```bash
git clone https://github.com/cdelhierro5/devmind
cd devmind
pip install -e .
pytest tests/ -v
```

```
30 tests covering:
- Models: DevMindResult, Plan, Implementation, AgentMessage
- GitHub provider: URL parsing, diff parsing
- Planner: JSON parsing, fallback handling
- Coder: file block parsing, test routing, content cleaning
- Scribe: block extraction, fallback PR body
- Orchestrator: full pipeline, error handling, agent coordination
- DevMind engine: dry run, API key validation, end-to-end flow
```

---

## Requirements

- Python 3.11+
- `anthropic` (the only runtime dependency)
- Anthropic API key (Claude Opus)
- GitHub token (for repo access and PR creation)

```bash
pip install anthropic
```

---

## Configuration

| Variable | Description | Required |
|---|---|---|
| `ANTHROPIC_API_KEY` | Anthropic API key | Yes |
| `GITHUB_TOKEN` | GitHub personal access token | For repo access / PR creation |

GitHub token needs: `repo` scope (for private repos) or `public_repo` (for public repos).

---

## Roadmap

- [ ] **Streaming output** — see agent responses in real time as they're generated
- [ ] **GitLab support** — same workflow for GitLab merge requests
- [ ] **Memory** — agents remember previous runs on the same repo
- [ ] **Interactive mode** — review and edit the plan before Coder runs
- [ ] **Multi-file context** — Scout reads full file contents, not just structure
- [ ] **Web search** — Scout searches the web for library docs and best practices
- [ ] **Self-healing** — if tests fail, Coder retries with the error as context

---

## Contributing

```bash
git clone https://github.com/cdelhierro5/devmind
cd devmind
pip install -e .
pytest tests/ -v   # All 30 should pass
```

New agents, providers (GitLab, Bitbucket), and task examples are especially welcome.

## License

MIT
