"""
Coder Agent
Implements the code based on the Planner's design.
Generates production-ready files and tests.
"""

import re
import anthropic
from devmind.agents.base import BaseAgent
from devmind.models import AgentRole, Plan, RepoContext, Implementation, DevMindResult

SYSTEM = """You are the Coder agent in a multi-agent development system called DevMind.

Your role is to IMPLEMENT the code. You receive a technical plan and repo context,
and you produce production-ready code.

Rules:
1. Follow the exact conventions of the existing codebase (naming, style, patterns)
2. Write complete, working files — no stubs, no TODOs, no placeholders
3. Include proper error handling
4. Write real tests that actually test behavior (no assert True, no empty tests)
5. Code must be ready to merge — no demo shortcuts

For each file, use this exact format:
===FILE: path/to/file.py===
<complete file content here>
===END===

Produce ALL files from the plan. Tests go in files prefixed with test_."""

SYSTEM_SINGLE = """You are the Coder agent in a multi-agent development system.
Implement a single file completely. No stubs, no TODOs. Production-ready code only.
Return ONLY the file content, no explanation."""


class CoderAgent(BaseAgent):

    def __init__(self, client: anthropic.Anthropic):
        super().__init__(client, AgentRole.CODER)

    def implement(
        self,
        task: str,
        plan: Plan,
        ctx: RepoContext,
        scout_findings: str,
        result: DevMindResult,
    ) -> Implementation:
        total_files = len(plan.files_to_create) + len(plan.files_to_modify)
        result.log(AgentRole.CODER, f"Implementing {total_files} files...")

        impl = Implementation(explanation=f"Implementation of: {task}")

        all_files = plan.files_to_create + plan.files_to_modify

        if total_files <= 3:
            # Implement all in one shot
            self._implement_batch(task, plan, ctx, scout_findings, impl, result)
        else:
            # Implement file by file for larger plans
            for file_path in all_files:
                self._implement_single(
                    task, file_path, plan, ctx, scout_findings, impl, result
                )

        # Implement tests
        for test_spec in plan.tests_needed:
            test_path = test_spec.split(":")[0].strip()
            if not any(test_path in k for k in impl.tests):
                self._implement_test(
                    task, test_path, test_spec, plan, ctx, impl, result
                )

        result.log(
            AgentRole.CODER,
            f"Done: {len(impl.files)} source files, {len(impl.tests)} test files."
        )
        return impl

    def _implement_batch(
        self, task, plan, ctx, scout_findings, impl, result
    ):
        """Implement all files in one LLM call (for small plans)."""
        user_prompt = f"""
## Task
{task}

## Technical Plan
**Summary:** {plan.summary}

**Steps:**
{chr(10).join(f"{i+1}. {s}" for i, s in enumerate(plan.steps))}

**Files to create:** {", ".join(plan.files_to_create) or "none"}
**Files to modify:** {", ".join(plan.files_to_modify) or "none"}

## Repository Context
**Language:** {ctx.language}
**Key files:**
{chr(10).join(f"- {p}" for p in list(ctx.key_files.keys())[:8])}

## Scout's Findings (conventions & patterns)
{scout_findings[:2000]}

---
Implement ALL files now. Use the ===FILE: path===...===END=== format for each.
"""
        raw = self._call(SYSTEM, user_prompt, result, max_tokens=4096)
        self._parse_files(raw, impl)

    def _implement_single(
        self, task, file_path, plan, ctx, scout_findings, impl, result
    ):
        """Implement a single file."""
        result.log(AgentRole.CODER, f"  Writing {file_path}...")
        user_prompt = f"""
Task: {task}

Implement this specific file: {file_path}

Plan summary: {plan.summary}

Repo language: {ctx.language}
Existing patterns (from Scout):
{scout_findings[:1500]}

Write the complete content of {file_path}.
"""
        content = self._call(SYSTEM_SINGLE, user_prompt, result, max_tokens=3000)
        content = self._clean_content(content)
        if file_path.endswith(("test_", "_test.py")) or "/test" in file_path:
            impl.tests[file_path] = content
        else:
            impl.files[file_path] = content

    def _implement_test(
        self, task, test_path, test_spec, plan, ctx, impl, result
    ):
        """Implement a test file."""
        result.log(AgentRole.CODER, f"  Writing tests: {test_path}...")
        source_files = "\n".join(
            f"### {p}\n```python\n{c[:500]}\n```"
            for p, c in impl.files.items()
        )
        user_prompt = f"""
Task: {task}
Test spec: {test_spec}

Source files implemented:
{source_files}

Repo: {ctx.language}, conventions from Scout.

Write complete tests for: {test_path}
Tests must use real assertions — no assert True, no empty test bodies.
"""
        content = self._call(SYSTEM_SINGLE, user_prompt, result, max_tokens=2000)
        impl.tests[test_path] = self._clean_content(content)

    def _parse_files(self, raw: str, impl: Implementation):
        """Parse ===FILE: path===...===END=== blocks."""
        pattern = re.compile(
            r"===FILE:\s*(.+?)===\s*\n([\s\S]+?)===END===",
            re.MULTILINE
        )
        for match in pattern.finditer(raw):
            path = match.group(1).strip()
            content = match.group(2).strip()
            if "test_" in path or "_test." in path or path.startswith("test"):
                impl.tests[path] = content
            else:
                impl.files[path] = content

        # If no blocks found, try to use the whole response as one file
        if not impl.files and not impl.tests:
            impl.files["implementation.py"] = self._clean_content(raw)

    def _clean_content(self, content: str) -> str:
        """Remove markdown code fences if LLM adds them."""
        content = re.sub(r"^```[\w]*\n?", "", content.strip())
        content = re.sub(r"\n?```$", "", content)
        return content.strip()
