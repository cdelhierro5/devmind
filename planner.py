"""
Planner Agent
Designs the technical solution based on Scout's findings.
Produces a structured plan that the Coder agent will execute.
"""

import json
import re
import anthropic
from devmind.agents.base import BaseAgent
from devmind.models import AgentRole, Plan, DevMindResult

SYSTEM = """You are the Planner agent in a multi-agent development system called DevMind.

Your role is to DESIGN the technical solution. You receive:
- The task to implement
- Scout's research findings about the codebase

You produce a precise, structured implementation plan.

Your plan must be SPECIFIC and ACTIONABLE:
- List exact file paths to create or modify
- Describe each change in enough detail for a developer to implement it
- Include what tests are needed and where to put them
- Estimate complexity: low (< 50 lines), medium (50-200 lines), high (200+ lines)

CRITICAL: Respond ONLY with valid JSON. No prose, no markdown fences, just the JSON object.

JSON schema:
{
  "summary": "One paragraph description of the solution approach",
  "steps": ["Step 1: ...", "Step 2: ...", ...],
  "files_to_create": ["path/to/new_file.py", ...],
  "files_to_modify": ["path/to/existing_file.py", ...],
  "tests_needed": ["tests/test_feature.py: test_X, test_Y", ...],
  "estimated_complexity": "low|medium|high"
}"""


class PlannerAgent(BaseAgent):

    def __init__(self, client: anthropic.Anthropic):
        super().__init__(client, AgentRole.PLANNER)

    def plan(
        self,
        task: str,
        scout_findings: str,
        result: DevMindResult,
    ) -> Plan:
        result.log(AgentRole.PLANNER, "Designing technical solution...")

        user_prompt = f"""
## Task
{task}

## Scout's Research Findings
{scout_findings}

---
Design the implementation plan. Respond with ONLY the JSON object, no other text.
"""
        raw = self._call(SYSTEM, user_prompt, result, max_tokens=2000)

        # Parse JSON — extract from response even if LLM adds text
        plan = self._parse_plan(raw)
        result.log(
            AgentRole.PLANNER,
            f"Plan ready: {len(plan.steps)} steps, "
            f"{len(plan.files_to_create)} new files, "
            f"{len(plan.files_to_modify)} files to modify. "
            f"Complexity: {plan.estimated_complexity}"
        )
        return plan

    def _parse_plan(self, raw: str) -> Plan:
        """Extract JSON plan from LLM response."""
        # Try direct parse
        try:
            data = json.loads(raw.strip())
            return self._dict_to_plan(data)
        except json.JSONDecodeError:
            pass

        # Extract JSON block
        match = re.search(r"\{[\s\S]+\}", raw)
        if match:
            try:
                data = json.loads(match.group(0))
                return self._dict_to_plan(data)
            except json.JSONDecodeError:
                pass

        # Fallback: build minimal plan from text
        return Plan(
            summary=raw[:500],
            steps=["Implement the requested changes based on Scout's findings"],
            files_to_create=[],
            files_to_modify=[],
            tests_needed=["tests/test_implementation.py"],
            estimated_complexity="medium",
        )

    def _dict_to_plan(self, data: dict) -> Plan:
        return Plan(
            summary=data.get("summary", ""),
            steps=data.get("steps", []),
            files_to_create=data.get("files_to_create", []),
            files_to_modify=data.get("files_to_modify", []),
            tests_needed=data.get("tests_needed", []),
            estimated_complexity=data.get("estimated_complexity", "medium"),
        )
