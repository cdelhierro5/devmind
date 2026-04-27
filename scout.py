"""
Scout Agent
Investigates the repository and researches relevant context.
Combines repo analysis + web search simulation to understand:
- What the codebase does and how it's structured
- Patterns, conventions, and technologies used
- Relevant best practices for the requested task
"""

import anthropic
from devmind.agents.base import BaseAgent
from devmind.models import AgentRole, RepoContext, DevMindResult

SYSTEM = """You are the Scout agent in a multi-agent development system called DevMind.

Your role is to INVESTIGATE and RESEARCH. Given a repository's structure and a task,
you produce a detailed findings report that other agents will use to plan and implement.

Your findings must include:
1. REPO OVERVIEW — what the codebase does, its architecture, key patterns
2. RELEVANT CODE — specific files, functions, or patterns relevant to the task
3. CONVENTIONS — coding style, naming patterns, how tests are structured
4. DEPENDENCIES — which libraries are available to use
5. TASK ANALYSIS — what exactly needs to be done, potential challenges, edge cases
6. BEST PRACTICES — industry standards for this type of task

Be specific and technical. Other agents depend entirely on your research.
Format your output with clear sections using markdown headers."""


class ScoutAgent(BaseAgent):

    def __init__(self, client: anthropic.Anthropic):
        super().__init__(client, AgentRole.SCOUT)

    def investigate(
        self, task: str, ctx: RepoContext, result: DevMindResult
    ) -> str:
        result.log(AgentRole.SCOUT, f"Investigating repo: {ctx.url}")
        result.log(AgentRole.SCOUT, f"Reading {len(ctx.key_files)} key files...")

        key_files_summary = "\n\n".join(
            f"### {path}\n```\n{content[:800]}\n```"
            for path, content in list(ctx.key_files.items())[:6]
        )

        user_prompt = f"""
## Task to implement
{task}

## Repository: {ctx.url}
**Language:** {ctx.language}
**Description:** {ctx.description}

## Directory structure
```
{ctx.structure[:2000]}
```

## Key files
{key_files_summary}

## README (excerpt)
{ctx.readme[:1500]}

## Recent commits
{chr(10).join(f"- {c}" for c in ctx.recent_commits)}

## Known dependencies
{", ".join(ctx.dependencies) if ctx.dependencies else "unknown"}

---
Produce a comprehensive research report that will guide the Planner and Coder agents
to implement: **{task}**
"""
        findings = self._call(SYSTEM, user_prompt, result, max_tokens=3000)
        result.log(AgentRole.SCOUT, "Research complete.")
        return findings
