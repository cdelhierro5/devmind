"""
Orchestrator Agent
The brain of DevMind. Coordinates Scout → Planner → Coder → Scribe.
Decides strategy, handles errors, and produces the final result.
"""

import time
import re
import anthropic
from devmind.agents.base import BaseAgent
from devmind.agents.scout import ScoutAgent
from devmind.agents.planner import PlannerAgent
from devmind.agents.coder import CoderAgent
from devmind.agents.scribe import ScribeAgent
from devmind.models import AgentRole, RepoContext, DevMindResult, TaskStatus


class OrchestratorAgent(BaseAgent):

    def __init__(self, client: anthropic.Anthropic):
        super().__init__(client, AgentRole.ORCHESTRATOR)
        self.scout = ScoutAgent(client)
        self.planner = PlannerAgent(client)
        self.coder = CoderAgent(client)
        self.scribe = ScribeAgent(client)

    def run(self, task: str, ctx: RepoContext, result: DevMindResult) -> DevMindResult:
        """
        Execute the full multi-agent pipeline:
        Scout → Planner → Coder → Scribe
        """
        start = time.time()
        result.status = TaskStatus.RUNNING

        result.log(AgentRole.ORCHESTRATOR, f"Starting pipeline for: {task}")
        result.log(AgentRole.ORCHESTRATOR, f"Target: {ctx.url} ({ctx.language})")

        try:
            # ── Phase 1: Scout ──────────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 1/4 — Scout: investigating repo...")
            findings = self.scout.investigate(task, ctx, result)
            result.scout_findings = findings

            # ── Phase 2: Planner ────────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 2/4 — Planner: designing solution...")
            plan = self.planner.plan(task, findings, result)
            result.plan = plan

            result.log(
                AgentRole.ORCHESTRATOR,
                f"Plan: {len(plan.steps)} steps, "
                f"complexity={plan.estimated_complexity}"
            )

            # ── Phase 3: Coder ──────────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 3/4 — Coder: implementing...")
            impl = self.coder.implement(task, plan, ctx, findings, result)
            result.implementation = impl

            # ── Phase 4: Scribe ─────────────────────────────────────────────
            result.log(AgentRole.ORCHESTRATOR, "Phase 4/4 — Scribe: documenting...")
            pr_body, docs = self.scribe.document(task, plan, impl, findings, result)
            result.pr_body = pr_body
            result.documentation = docs

            result.status = TaskStatus.DONE
            result.log(AgentRole.ORCHESTRATOR, "✅ Pipeline complete.")

        except Exception as e:
            result.status = TaskStatus.FAILED
            result.error = str(e)
            result.log(AgentRole.ORCHESTRATOR, f"❌ Pipeline failed: {e}")

        result.elapsed_seconds = round(time.time() - start, 1)
        return result
