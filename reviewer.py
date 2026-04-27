"""
Reviewer Agent (6th agent)
Validates the Coder's implementation before it gets pushed.
Checks for: correctness, security issues, missing tests, 
consistency with repo conventions, and obvious bugs.

If issues are found, returns a list of fixes needed.
Coder can then address them in a second pass.
"""

import re
import anthropic
from devmind.agents.base import BaseAgent
from devmind.models import AgentRole, Plan, Implementation, DevMindResult


SYSTEM = """You are the Reviewer agent in DevMind, a multi-agent development system.

Your role is to REVIEW the code produced by the Coder agent before it gets pushed.
You are a senior developer doing a thorough code review.

Review for:
1. CORRECTNESS — does the code actually implement what was asked?
2. BUGS — obvious errors, off-by-one, unhandled edge cases, wrong logic
3. SECURITY — hardcoded secrets, SQL injection, missing input validation
4. TESTS — are the tests real? Do they actually test behavior? No assert True.
5. CONVENTIONS — does it match the repo's style and patterns?
6. COMPLETENESS — are there missing pieces the Coder forgot?
7. IMPORTS — are all imports present? Any hallucinated library names?

Respond in this format:
===VERDICT===
APPROVED | NEEDS_FIXES
===END===

===ISSUES===
(List each issue as: SEVERITY[critical|high|medium|low]: description)
If no issues: write "None"
===END===

===FIXED_FILES===
(If NEEDS_FIXES: provide corrected versions using ===FILE: path===...===END=== format)
(If APPROVED: leave empty)
===END===

Be a strict reviewer but pragmatic — don't block for style nitpicks."""


class ReviewerAgent(BaseAgent):

    def __init__(self, client: anthropic.Anthropic):
        super().__init__(client, AgentRole.ORCHESTRATOR)  # Uses orchestrator role visually
        self._role_label = "reviewer"

    def review(
        self,
        task: str,
        plan: Plan,
        impl: Implementation,
        scout_findings: str,
        result: DevMindResult,
    ) -> tuple[bool, Implementation]:
        """
        Review the implementation.
        Returns (approved: bool, implementation: Implementation)
        If not approved, returns a patched Implementation.
        """
        result.log(AgentRole.ORCHESTRATOR, "🔍 Reviewer: validating implementation...")

        # Build code summary for review
        all_code = "\n\n".join(
            f"===FILE: {path}===\n{content}\n===END==="
            for path, content in {**impl.files, **impl.tests}.items()
        )

        user_prompt = f"""
## Task that was implemented
{task}

## Original plan
{plan.summary}

Steps:
{chr(10).join(f"- {s}" for s in plan.steps)}

## Scout's conventions (what the codebase expects)
{scout_findings[:1000]}

## Code to review
{all_code[:6000]}

---
Review this implementation thoroughly.
"""
        raw = self._call(SYSTEM, user_prompt, result, max_tokens=3000)

        verdict = self._extract_block(raw, "VERDICT").strip()
        issues_text = self._extract_block(raw, "ISSUES").strip()
        fixes_text = self._extract_block(raw, "FIXED_FILES").strip()

        approved = verdict.upper().startswith("APPROVED")

        # Log issues
        if issues_text and issues_text.lower() != "none":
            issues = [l.strip() for l in issues_text.splitlines() if l.strip()]
            critical = [i for i in issues if "critical" in i.lower()]
            high = [i for i in issues if "high" in i.lower()]

            for issue in issues[:6]:
                result.log(AgentRole.ORCHESTRATOR, f"  ⚠️  {issue}")

            if critical:
                result.log(
                    AgentRole.ORCHESTRATOR,
                    f"  🔴 {len(critical)} critical issue(s) — applying fixes..."
                )
                approved = False

        if approved:
            result.log(AgentRole.ORCHESTRATOR, "✅ Reviewer: implementation approved.")
            return True, impl

        # Apply fixes if provided
        if fixes_text:
            result.log(AgentRole.ORCHESTRATOR, "Reviewer: applying fixes...")
            patched = self._apply_fixes(fixes_text, impl)
            result.log(
                AgentRole.ORCHESTRATOR,
                f"Reviewer: fixed {len(patched.files) + len(patched.tests)} files."
            )
            return False, patched

        result.log(AgentRole.ORCHESTRATOR, "Reviewer: issues found but no fixes provided.")
        return False, impl

    def _extract_block(self, raw: str, tag: str) -> str:
        match = re.search(rf"==={tag}===\s*\n([\s\S]+?)===END===", raw)
        return match.group(1).strip() if match else ""

    def _apply_fixes(self, fixes_text: str, original: Implementation) -> Implementation:
        """Parse fixed files and merge into original implementation."""
        pattern = re.compile(
            r"===FILE:\s*(.+?)===\s*\n([\s\S]+?)(?:===END===|$)",
            re.MULTILINE
        )
        patched_files = dict(original.files)
        patched_tests = dict(original.tests)

        for match in pattern.finditer(fixes_text):
            path = match.group(1).strip()
            content = match.group(2).strip()
            if "test_" in path or "_test." in path or "/test" in path:
                patched_tests[path] = content
            else:
                patched_files[path] = content

        return Implementation(
            files=patched_files,
            tests=patched_tests,
            explanation=original.explanation + " (reviewed & patched)",
        )
