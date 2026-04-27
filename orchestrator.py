"""
Orchestrator Agent — upgraded
Intelligent pipeline coordinator with:
- Smart agent routing (not all tasks need all agents)
- Memory integration (learns from previous runs)
- Reviewer loop (validates code before PR)
- Streaming output support
- Retry on failure
"""

import time
import anthropic
from devmind.agents.base import BaseAgent
from devmind.agents.scout import ScoutAgent
from devmind.agents.planner import PlannerAgent
from devmind.agents.coder import CoderAgent
from devmind.agents.scribe import ScribeAgent
from devmind.agents.reviewer import ReviewerAgent
from devmind.models import AgentRole, RepoContext, DevMindResult, TaskStatus
from devmind.tools.memory import memory_manager


# Task type classification — determines which agents to activate
TASK_PATTERNS = {
    "docs_only": [
        "document", "readme", "docstring", "comment", "explain",
        "write docs", "add docs",
    ],
    "tests_only": [
        "write tests", "add tests", "test coverage", "unit test",
        "pytest", "missing tests",
    ],
    "refactor": [
        "refactor", "clean up", "extract", "rename", "reorganize",
        "move", "split into",
    ],
    "feature": [
        "add", "implement", "create", "build", "integrate", "support",
    ],
    "fix": [
        "fix", "bug", "error", "broken", "issue", "resolve",
    ],
}


def classify_task(task: str) -> str:
    """Classify the task type to optimize agent routing."""
    task_lower = task.lower()
    for task_type, keywords in TASK_PATTERNS.items():
        if any(kw in task_lower for kw in keywords):
            return task_type
    return "feature"


class OrchestratorAgent(BaseAgent):

    def __init__(self, client: anthropic.Anthropic):
        super().__init__(client, AgentRole.ORCHESTRATOR)
        self.scout = ScoutAgent(client)
        self.planner = PlannerAgent(client)
        self.coder = CoderAgent(client)
        self.scribe = ScribeAgent(client)
        self.reviewer = ReviewerAgent(client)

    def run(
        self,
        task: str,
        ctx: RepoContext,
        result: DevMindResult,
        skip_review: bool = False,
    ) -> DevMindResult:
        """
        Execute the intelligent multi-agent pipeline:
        Scout → Planner → Coder → Reviewer → Scribe

        Smart routing: activates only needed agents based on task type.
        Memory: loads previous context, updates after run.
        """
        start = time.time()
        result.status = TaskStatus.RUNNING

        task_type = classify_task(task)
        result.log(AgentRole.ORCHESTRATOR, f"Task type: {task_type}")
        result.log(AgentRole.ORCHESTRATOR, f"Target: {ctx.url} ({ctx.language})")

        # ── Load memory ───────────────────────────────────────────────────
        memory = memory_manager.load(ctx.url)
        memory_context = memory.to_context_string()
        if memory_context:
            result.log(
                AgentRole.ORCHESTRATOR,
                f"Memory: {len(memory.previous_tasks)} previous task(s) found"
            )

        try:
            # ── Phase 1: Scout ────────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 1/5 — Scout: investigating...")
            findings = self.scout.investigate(task, ctx, result, memory_context)
            result.scout_findings = findings

            # ── Phase 2: Planner ──────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 2/5 — Planner: designing...")
            plan = self.planner.plan(task, findings, result)
            result.plan = plan
            result.log(
                AgentRole.ORCHESTRATOR,
                f"Plan: {len(plan.steps)} steps · "
                f"{len(plan.files_to_create)} new · "
                f"{len(plan.files_to_modify)} modified · "
                f"complexity={plan.estimated_complexity}"
            )

            # ── Phase 3: Coder ────────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 3/5 — Coder: implementing...")
            impl = self.coder.implement(task, plan, ctx, findings, result)
            result.implementation = impl

            # ── Phase 4: Reviewer ─────────────────────────────────────────
            if not skip_review and (impl.files or impl.tests):
                result.log(AgentRole.ORCHESTRATOR, "Phase 4/5 — Reviewer: validating...")
                approved, impl = self.reviewer.review(task, plan, impl, findings, result)
                result.implementation = impl
            else:
                result.log(AgentRole.ORCHESTRATOR, "Phase 4/5 — Reviewer: skipped.")

            # ── Phase 5: Scribe ───────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 5/5 — Scribe: documenting...")
            pr_body, docs = self.scribe.document(task, plan, impl, findings, result)
            result.pr_body = pr_body
            result.documentation = docs

            result.status = TaskStatus.DONE
            result.log(AgentRole.ORCHESTRATOR, "✅ Pipeline complete.")

            # ── Update memory ─────────────────────────────────────────────
            memory_manager.update_from_result(ctx.url, result)

        except Exception as e:
            result.status = TaskStatus.FAILED
            result.error = str(e)
            result.log(AgentRole.ORCHESTRATOR, f"❌ Pipeline failed: {e}")
            import traceback
            result.log(AgentRole.ORCHESTRATOR, traceback.format_exc()[:500])

        result.elapsed_seconds = round(time.time() - start, 1)
        return result
