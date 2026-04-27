"""
DevMind — Main engine.
Public API for running the multi-agent pipeline.
"""

import os
import anthropic
from devmind.models import DevMindResult, TaskStatus
from devmind.agents.orchestrator import OrchestratorAgent
from devmind.providers.github import GitHubProvider, parse_repo_url


class DevMind:
    """
    Main DevMind class. Entry point for all operations.

    Usage:
        dm = DevMind(anthropic_key="...", github_token="...")
        result = dm.run(
            task="Add input validation to the /api/users endpoint",
            repo="https://github.com/owner/repo",
        )
        print(result.summary())
    """

    def __init__(
        self,
        anthropic_key: str = None,
        github_token: str = None,
    ):
        self.anthropic_key = anthropic_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.github_token = github_token or os.environ.get("GITHUB_TOKEN", "")

        if not self.anthropic_key:
            raise ValueError("ANTHROPIC_API_KEY is required")

        self.client = anthropic.Anthropic(api_key=self.anthropic_key)
        self.orchestrator = OrchestratorAgent(self.client)
        self.gh = GitHubProvider(self.github_token) if self.github_token else None

    def run(
        self,
        task: str,
        repo: str,
        create_pr: bool = False,
        branch_name: str = None,
        dry_run: bool = False,
    ) -> DevMindResult:
        """
        Run the full multi-agent pipeline on a repository.

        Args:
            task:        Natural language description of what to implement
            repo:        GitHub repo URL or "owner/repo" format
            create_pr:   If True, creates a real GitHub PR with the implementation
            branch_name: Branch name for the PR (auto-generated if not set)
            dry_run:     If True, runs agents but skips GitHub API calls

        Returns:
            DevMindResult with all agent outputs and implementation
        """
        owner, repo_name = parse_repo_url(repo)
        result = DevMindResult(task=task, repo_url=f"https://github.com/{owner}/{repo_name}")

        # Fetch repo context
        if self.gh and not dry_run:
            print(f"  📡 Fetching repo context for {owner}/{repo_name}...")
            ctx = self.gh.get_repo_context(owner, repo_name)
        else:
            # Minimal context for dry runs / testing
            from devmind.models import RepoContext
            ctx = RepoContext(
                url=f"https://github.com/{owner}/{repo_name}",
                owner=owner,
                repo=repo_name,
                language="Python",
                description="Repository for analysis",
            )

        # Run the agent pipeline
        result = self.orchestrator.run(task, ctx, result)

        # Create GitHub PR if requested
        if create_pr and result.status == TaskStatus.DONE and self.gh and not dry_run:
            self._create_pr(result, owner, repo_name, task, branch_name)

        return result

    def _create_pr(
        self,
        result: DevMindResult,
        owner: str,
        repo: str,
        task: str,
        branch_name: str = None,
    ):
        """Push implementation and create a PR."""
        import re
        from devmind.models import AgentRole

        if not result.implementation:
            return

        # Generate branch name
        if not branch_name:
            slug = re.sub(r"[^a-z0-9]+", "-", task.lower())[:40].strip("-")
            branch_name = f"devmind/{slug}"

        result.log(AgentRole.ORCHESTRATOR, f"Creating branch: {branch_name}")

        created = self.gh.create_branch(owner, repo, branch_name)
        if not created:
            result.log(AgentRole.ORCHESTRATOR, "⚠️  Could not create branch (may already exist)")

        # Push all files
        all_files = {
            **result.implementation.files,
            **result.implementation.tests,
        }

        for path, content in all_files.items():
            ok = self.gh.create_or_update_file(
                owner, repo, path, content,
                message=f"devmind: {task[:60]}",
                branch=branch_name,
            )
            status = "✓" if ok else "✗"
            result.log(AgentRole.ORCHESTRATOR, f"  {status} {path}")

        # Create PR
        pr_title = f"[DevMind] {task[:70]}"
        pr_url = self.gh.create_pr(
            owner, repo,
            title=pr_title,
            body=result.pr_body,
            head=branch_name,
        )

        if pr_url:
            result.log(AgentRole.ORCHESTRATOR, f"✅ PR created: {pr_url}")
        else:
            result.log(AgentRole.ORCHESTRATOR, "⚠️  Could not create PR")
