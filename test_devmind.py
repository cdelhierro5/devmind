"""
DevMind Test Suite
Tests all components without requiring API keys.
Run: pytest tests/ -v
"""

import pytest
import json
from unittest.mock import MagicMock, patch
from devmind.models import (
    AgentRole, TaskStatus, Plan, Implementation,
    RepoContext, DevMindResult, AgentMessage
)
from devmind.providers.github import parse_repo_url, GitHubProvider


# ─── Model Tests ──────────────────────────────────────────────────────────────

class TestModels:

    def test_devmind_result_log(self):
        result = DevMindResult(task="test", repo_url="https://github.com/a/b")
        result.log(AgentRole.SCOUT, "Hello")
        assert len(result.messages) == 1
        assert result.messages[0].role == AgentRole.SCOUT
        assert result.messages[0].content == "Hello"

    def test_devmind_result_summary_pending(self):
        result = DevMindResult(task="Add tests", repo_url="https://github.com/a/b")
        summary = result.summary()
        assert "Add tests" in summary
        assert "pending" in summary

    def test_devmind_result_summary_with_plan(self):
        result = DevMindResult(task="Add tests", repo_url="https://github.com/a/b")
        result.plan = Plan(
            summary="Add pytest tests",
            steps=["Create test file", "Write tests"],
            files_to_create=["tests/test_api.py"],
            tests_needed=["tests/test_api.py"],
        )
        result.implementation = Implementation(
            files={"src/api.py": "code"},
            tests={"tests/test_api.py": "tests"},
        )
        summary = result.summary()
        assert "Steps:   2" in summary
        assert "Files:   1" in summary

    def test_agent_message_str(self):
        msg = AgentMessage(role=AgentRole.SCOUT, content="Found 3 files")
        assert "SCOUT" in str(msg)
        assert "Found 3 files" in str(msg)

    def test_plan_defaults(self):
        plan = Plan(summary="Do something")
        assert plan.steps == []
        assert plan.estimated_complexity == "medium"

    def test_implementation_defaults(self):
        impl = Implementation()
        assert impl.files == {}
        assert impl.tests == {}


# ─── GitHub Provider Tests ────────────────────────────────────────────────────

class TestGitHubProvider:

    def test_parse_repo_url_full(self):
        owner, repo = parse_repo_url("https://github.com/cdelhierro5/devmind")
        assert owner == "cdelhierro5"
        assert repo == "devmind"

    def test_parse_repo_url_short(self):
        owner, repo = parse_repo_url("cdelhierro5/devmind")
        assert owner == "cdelhierro5"
        assert repo == "devmind"

    def test_parse_repo_url_with_git(self):
        owner, repo = parse_repo_url("https://github.com/owner/repo.git")
        assert owner == "owner"
        assert repo == "repo"

    def test_parse_repo_url_invalid(self):
        with pytest.raises(ValueError):
            parse_repo_url("not-a-url")

    def test_parse_repo_url_trailing_slash(self):
        owner, repo = parse_repo_url("https://github.com/owner/repo/")
        assert owner == "owner"
        assert repo == "repo"


# ─── Planner Agent Tests ─────────────────────────────────────────────────────

class TestPlannerAgent:

    def _make_planner(self):
        from devmind.agents.planner import PlannerAgent
        mock_client = MagicMock()
        return PlannerAgent(mock_client)

    def test_parse_plan_valid_json(self):
        planner = self._make_planner()
        raw = json.dumps({
            "summary": "Add rate limiting",
            "steps": ["Step 1", "Step 2"],
            "files_to_create": ["middleware/rate_limit.py"],
            "files_to_modify": ["app.py"],
            "tests_needed": ["tests/test_rate_limit.py"],
            "estimated_complexity": "medium",
        })
        plan = planner._parse_plan(raw)
        assert plan.summary == "Add rate limiting"
        assert len(plan.steps) == 2
        assert "middleware/rate_limit.py" in plan.files_to_create
        assert plan.estimated_complexity == "medium"

    def test_parse_plan_json_in_text(self):
        """LLM sometimes adds text around the JSON."""
        planner = self._make_planner()
        raw = 'Here is the plan:\n```json\n' + json.dumps({
            "summary": "Add validation",
            "steps": ["Validate input"],
            "files_to_create": [],
            "files_to_modify": ["api.py"],
            "tests_needed": [],
            "estimated_complexity": "low",
        }) + '\n```'
        plan = planner._parse_plan(raw)
        assert plan.summary == "Add validation"
        assert plan.estimated_complexity == "low"

    def test_parse_plan_fallback(self):
        """Invalid JSON falls back to minimal plan."""
        planner = self._make_planner()
        plan = planner._parse_plan("This is not JSON at all")
        assert plan.summary != ""
        assert len(plan.steps) >= 1

    def test_dict_to_plan(self):
        planner = self._make_planner()
        data = {
            "summary": "Test",
            "steps": ["a", "b", "c"],
            "files_to_create": ["new.py"],
            "files_to_modify": ["old.py"],
            "tests_needed": ["test_new.py"],
            "estimated_complexity": "high",
        }
        plan = planner._dict_to_plan(data)
        assert plan.estimated_complexity == "high"
        assert len(plan.steps) == 3


# ─── Coder Agent Tests ────────────────────────────────────────────────────────

class TestCoderAgent:

    def _make_coder(self):
        from devmind.agents.coder import CoderAgent
        mock_client = MagicMock()
        return CoderAgent(mock_client)

    def test_parse_files_single(self):
        coder = self._make_coder()
        impl = Implementation()
        raw = """===FILE: src/api.py===
def hello():
    return "world"
===END==="""
        coder._parse_files(raw, impl)
        assert "src/api.py" in impl.files
        assert 'def hello()' in impl.files["src/api.py"]

    def test_parse_files_multiple(self):
        coder = self._make_coder()
        impl = Implementation()
        raw = """===FILE: src/utils.py===
def util(): pass
===END===
===FILE: tests/test_utils.py===
def test_util(): assert True
===END==="""
        coder._parse_files(raw, impl)
        assert "src/utils.py" in impl.files
        assert "tests/test_utils.py" in impl.tests

    def test_parse_files_test_routing(self):
        """Files with test_ prefix go to impl.tests."""
        coder = self._make_coder()
        impl = Implementation()
        raw = "===FILE: test_api.py===\ndef test_x(): pass\n===END==="
        coder._parse_files(raw, impl)
        assert "test_api.py" in impl.tests
        assert "test_api.py" not in impl.files

    def test_clean_content_removes_fences(self):
        coder = self._make_coder()
        raw = "```python\ndef foo(): pass\n```"
        clean = coder._clean_content(raw)
        assert "```" not in clean
        assert "def foo(): pass" in clean

    def test_clean_content_no_fences(self):
        coder = self._make_coder()
        raw = "def foo(): pass"
        assert coder._clean_content(raw) == "def foo(): pass"

    def test_parse_files_fallback(self):
        """If no blocks found, uses whole response as one file."""
        coder = self._make_coder()
        impl = Implementation()
        coder._parse_files("def some_function(): pass", impl)
        assert len(impl.files) == 1


# ─── Scribe Agent Tests ───────────────────────────────────────────────────────

class TestScribeAgent:

    def _make_scribe(self):
        from devmind.agents.scribe import ScribeAgent
        mock_client = MagicMock()
        return ScribeAgent(mock_client)

    def test_extract_block_pr_body(self):
        scribe = self._make_scribe()
        raw = "===PR_BODY===\n## Summary\nHello\n===END===\n===DOCS===\nNotes\n===END==="
        pr = scribe._extract_block(raw, "PR_BODY")
        assert "## Summary" in pr
        assert "Hello" in pr

    def test_extract_block_docs(self):
        scribe = self._make_scribe()
        raw = "===PR_BODY===\nbody\n===END===\n===DOCS===\nmy notes\n===END==="
        docs = scribe._extract_block(raw, "DOCS")
        assert "my notes" in docs

    def test_extract_block_missing(self):
        scribe = self._make_scribe()
        result = scribe._extract_block("no blocks here", "PR_BODY")
        assert result == ""

    def test_fallback_pr_body(self):
        scribe = self._make_scribe()
        plan = Plan(summary="Add rate limiting", steps=["Step 1"])
        impl = Implementation(
            files={"middleware.py": "code"},
            tests={"test_middleware.py": "tests"},
        )
        pr_body = scribe._fallback_pr_body("Add rate limiting", plan, impl)
        assert "## Summary" in pr_body
        assert "middleware.py" in pr_body
        assert "DevMind" in pr_body


# ─── Orchestrator Tests ───────────────────────────────────────────────────────

class TestOrchestrator:

    def _make_orchestrator_with_mocks(self):
        from devmind.agents.orchestrator import OrchestratorAgent
        mock_client = MagicMock()
        orch = OrchestratorAgent(mock_client)

        # Mock all sub-agents including reviewer
        orch.scout = MagicMock()
        orch.planner = MagicMock()
        orch.coder = MagicMock()
        orch.scribe = MagicMock()
        orch.reviewer = MagicMock()
        return orch

    def test_pipeline_runs_all_phases(self):
        orch = self._make_orchestrator_with_mocks()

        ctx = RepoContext(
            url="https://github.com/test/repo",
            owner="test", repo="repo",
            language="Python",
        )
        result = DevMindResult(task="Add tests", repo_url=ctx.url)

        # Setup mock returns
        orch.scout.investigate.return_value = "Scout findings"
        orch.planner.plan.return_value = Plan(
            summary="Plan summary",
            steps=["Step 1"],
            files_to_create=["new.py"],
            tests_needed=["test_new.py"],
        )
        impl_obj = Implementation(
            files={"new.py": "code"},
            tests={"test_new.py": "tests"},
        )
        orch.coder.implement.return_value = impl_obj
        orch.reviewer.review.return_value = (True, impl_obj)
        orch.scribe.document.return_value = ("## PR body", "docs notes")

        result = orch.run("Add tests", ctx, result)

        # All agents were called
        orch.scout.investigate.assert_called_once()
        orch.planner.plan.assert_called_once()
        orch.coder.implement.assert_called_once()
        orch.scribe.document.assert_called_once()

        assert result.status == TaskStatus.DONE
        assert result.scout_findings == "Scout findings"
        assert result.pr_body == "## PR body"

    def test_pipeline_handles_failure(self):
        orch = self._make_orchestrator_with_mocks()
        ctx = RepoContext(
            url="https://github.com/test/repo",
            owner="test", repo="repo",
        )
        result = DevMindResult(task="Fail task", repo_url=ctx.url)

        orch.scout.investigate.side_effect = RuntimeError("API error")

        result = orch.run("Fail task", ctx, result)

        assert result.status == TaskStatus.FAILED
        assert "API error" in result.error

    def test_result_messages_logged(self):
        orch = self._make_orchestrator_with_mocks()
        ctx = RepoContext(
            url="https://github.com/test/repo",
            owner="test", repo="repo",
        )
        result = DevMindResult(task="Test task", repo_url=ctx.url)

        orch.scout.investigate.return_value = "findings"
        orch.planner.plan.return_value = Plan(summary="plan")
        orch.coder.implement.return_value = Implementation()
        orch.scribe.document.return_value = ("pr", "docs")

        result = orch.run("Test task", ctx, result)

        # Should have messages from orchestrator
        orch_messages = [m for m in result.messages if m.role == AgentRole.ORCHESTRATOR]
        assert len(orch_messages) >= 4  # start + 4 phases + done


# ─── Integration: DevMind Engine ─────────────────────────────────────────────

class TestDevMindEngine:

    def test_engine_requires_api_key(self):
        from devmind.engine import DevMind
        with pytest.raises(ValueError, match="ANTHROPIC_API_KEY"):
            DevMind(anthropic_key="", github_token="")

    def test_engine_dry_run(self):
        """Full pipeline with mocked Anthropic client."""
        from devmind.engine import DevMind

        with patch("anthropic.Anthropic") as MockAnthropic:
            # Setup mock response
            mock_response = MagicMock()
            mock_response.content = [MagicMock(text=json.dumps({
                "summary": "Add rate limiting middleware",
                "steps": ["Create middleware", "Register it", "Write tests"],
                "files_to_create": ["middleware/rate_limit.py"],
                "files_to_modify": ["app.py"],
                "tests_needed": ["tests/test_rate_limit.py"],
                "estimated_complexity": "medium",
            }))]
            mock_response.usage = MagicMock(input_tokens=100, output_tokens=200)

            # Scout and Scribe return text, Planner returns JSON
            scout_response = MagicMock()
            scout_response.content = [MagicMock(text="# Scout Findings\n\nThe repo uses Flask...")]
            scout_response.usage = MagicMock(input_tokens=50, output_tokens=150)

            coder_response = MagicMock()
            coder_response.content = [MagicMock(
                text="===FILE: middleware/rate_limit.py===\ndef rate_limit(): pass\n===END===\n"
                     "===FILE: tests/test_rate_limit.py===\ndef test_rate_limit(): assert True\n===END==="
            )]
            coder_response.usage = MagicMock(input_tokens=200, output_tokens=400)

            scribe_response = MagicMock()
            scribe_response.content = [MagicMock(
                text="===PR_BODY===\n## Summary\nAdded rate limiting\n===END===\n===DOCS===\nDocs\n===END==="
            )]
            scribe_response.usage = MagicMock(input_tokens=100, output_tokens=150)

            mock_client = MagicMock()
            reviewer_response = MagicMock()
            reviewer_response.content = [MagicMock(
                text="===VERDICT===\nAPPROVED\n===END===\n===ISSUES===\nNone\n===END===\n===FIXED_FILES===\n===END==="
            )]
            reviewer_response.usage = MagicMock(input_tokens=100, output_tokens=100)

            mock_client.messages.create.side_effect = [
                scout_response,     # Scout
                mock_response,      # Planner
                coder_response,     # Coder (batch)
                reviewer_response,  # Reviewer
                scribe_response,    # Scribe
            ]
            MockAnthropic.return_value = mock_client

            dm = DevMind(anthropic_key="fake-key", github_token="fake-token")
            result = dm.run(
                task="Add rate limiting",
                repo="owner/repo",
                dry_run=True,
            )

        assert result.status == TaskStatus.DONE
        assert result.scout_findings != ""
        assert result.plan is not None
        assert result.plan.estimated_complexity == "medium"
        assert result.implementation is not None
        assert result.tokens_used > 0
        assert result.elapsed_seconds >= 0  # may be 0 in fast mocked runs


# ─── New Feature Tests ────────────────────────────────────────────────────────

class TestWebSearch:

    def test_extract_libraries_from_task(self):
        from devmind.tools.web_search import extract_libraries_from_task
        libs = extract_libraries_from_task("Add rate limiting using redis", ["redis==4.0", "flask"])
        assert "redis" in libs

    def test_extract_libraries_empty_task(self):
        from devmind.tools.web_search import extract_libraries_from_task
        libs = extract_libraries_from_task("Add documentation", [])
        assert isinstance(libs, list)

    def test_search_returns_list(self):
        from devmind.tools.web_search import search
        # Should not crash even if network unavailable
        results = search("python rate limiting", max_results=3)
        assert isinstance(results, list)
        for r in results:
            assert "title" in r
            assert "snippet" in r


class TestMemory:

    def test_memory_load_new_repo(self):
        from devmind.tools.memory import MemoryManager
        mgr = MemoryManager()
        mem = mgr.load("https://github.com/test/nonexistent-repo-xyz")
        assert mem.repo_url == "https://github.com/test/nonexistent-repo-xyz"
        assert mem.previous_tasks == []

    def test_memory_add_task(self):
        from devmind.tools.memory import RepoMemory
        mem = RepoMemory(
            repo_url="https://github.com/test/repo",
            repo_hash="abc123",
        )
        mem.add_task("Add tests", "done", ["tests/test_api.py"])
        assert len(mem.previous_tasks) == 1
        assert mem.previous_tasks[0]["task"] == "Add tests"
        assert "tests/test_api.py" in mem.files_touched

    def test_memory_keeps_last_10_tasks(self):
        from devmind.tools.memory import RepoMemory
        mem = RepoMemory(repo_url="https://github.com/test/repo", repo_hash="abc")
        for i in range(15):
            mem.add_task(f"Task {i}", "done", [])
        assert len(mem.previous_tasks) <= 10

    def test_memory_context_string_empty(self):
        from devmind.tools.memory import RepoMemory
        mem = RepoMemory(repo_url="https://github.com/test/repo", repo_hash="abc")
        assert mem.to_context_string() == ""

    def test_memory_context_string_with_tasks(self):
        from devmind.tools.memory import RepoMemory
        mem = RepoMemory(repo_url="https://github.com/test/repo", repo_hash="abc")
        mem.add_task("Add rate limiting", "done", ["middleware.py"])
        ctx = mem.to_context_string()
        assert "Add rate limiting" in ctx
        assert "Memory" in ctx

    def test_memory_save_and_load(self, tmp_path, monkeypatch):
        """Memory persists between MemoryManager instances."""
        from devmind.tools import memory as mem_module
        monkeypatch.setattr(mem_module, "MEMORY_DIR", tmp_path)

        from devmind.tools.memory import MemoryManager, RepoMemory
        mgr = MemoryManager()
        mgr.MEMORY_DIR = tmp_path

        mem = mgr.load("https://github.com/save/test")
        mem.add_task("Test task", "done", ["file.py"])
        mgr.save(mem)

        # Load fresh
        mem2 = mgr.load("https://github.com/save/test")
        # Same manager, but re-read from disk
        assert isinstance(mem2, RepoMemory)


class TestReviewerAgent:

    def _make_reviewer(self):
        from devmind.agents.reviewer import ReviewerAgent
        mock_client = MagicMock()
        return ReviewerAgent(mock_client)

    def test_extract_block_verdict(self):
        reviewer = self._make_reviewer()
        raw = "===VERDICT===\nAPPROVED\n===END===\n===ISSUES===\nNone\n===END===\n===FIXED_FILES===\n===END==="
        verdict = reviewer._extract_block(raw, "VERDICT")
        assert verdict == "APPROVED"

    def test_extract_block_needs_fixes(self):
        reviewer = self._make_reviewer()
        raw = "===VERDICT===\nNEEDS_FIXES\n===END===\n===ISSUES===\ncritical: missing error handling\n===END===\n===FIXED_FILES===\n===END==="
        verdict = reviewer._extract_block(raw, "VERDICT")
        assert "NEEDS_FIXES" in verdict

    def test_apply_fixes_merges_files(self):
        reviewer = self._make_reviewer()
        original = Implementation(
            files={"src/api.py": "old code"},
            tests={"tests/test_api.py": "old tests"},
        )
        fixes = "===FILE: src/api.py===\nnew fixed code\n===END==="
        patched = reviewer._apply_fixes(fixes, original)
        assert patched.files["src/api.py"] == "new fixed code"
        assert "tests/test_api.py" in patched.tests  # preserved

    def test_review_approved_path(self):
        reviewer = self._make_reviewer()
        reviewer._call = MagicMock(return_value=(
            "===VERDICT===\nAPPROVED\n===END===\n"
            "===ISSUES===\nNone\n===END===\n"
            "===FIXED_FILES===\n===END==="
        ))

        result = DevMindResult(task="test", repo_url="https://github.com/a/b")
        plan = Plan(summary="Add feature", steps=["Step 1"])
        impl = Implementation(files={"api.py": "def f(): pass"})

        approved, returned_impl = reviewer.review("Add feature", plan, impl, "findings", result)
        assert approved is True
        assert returned_impl.files == impl.files

    def test_review_needs_fixes_path(self):
        reviewer = self._make_reviewer()
        reviewer._call = MagicMock(return_value=(
            "===VERDICT===\nNEEDS_FIXES\n===END===\n"
            "===ISSUES===\ncritical: SQL injection vulnerability\n===END===\n"
            "===FIXED_FILES===\n===FILE: api.py===\ndef f(): pass  # fixed\n===END===\n===END==="
        ))

        result = DevMindResult(task="test", repo_url="https://github.com/a/b")
        plan = Plan(summary="Add feature")
        impl = Implementation(files={"api.py": "vulnerable code"})

        approved, patched = reviewer.review("Add feature", plan, impl, "findings", result)
        assert approved is False
        assert "fixed" in patched.files.get("api.py", "")


class TestOrchestratorUpgraded:

    def test_classify_task(self):
        from devmind.agents.orchestrator import classify_task
        assert classify_task("Write tests for UserService") == "tests_only"
        assert classify_task("Add rate limiting to API") == "feature"
        assert classify_task("Fix the login bug") == "fix"
        assert classify_task("Refactor the database module") == "refactor"
        assert classify_task("Document the API endpoints") == "docs_only"

    def test_orchestrator_v2_has_reviewer(self):
        from devmind.agents.orchestrator import OrchestratorAgent
        mock_client = MagicMock()
        orch = OrchestratorAgent(mock_client)
        assert hasattr(orch, "reviewer")

    def test_orchestrator_skip_review(self):
        from devmind.agents.orchestrator import OrchestratorAgent
        mock_client = MagicMock()
        orch = OrchestratorAgent(mock_client)

        orch.scout = MagicMock()
        orch.planner = MagicMock()
        orch.coder = MagicMock()
        orch.scribe = MagicMock()
        orch.reviewer = MagicMock()

        orch.scout.investigate.return_value = "findings"
        orch.planner.plan.return_value = Plan(summary="plan")
        orch.coder.implement.return_value = Implementation()
        orch.scribe.document.return_value = ("pr", "docs")

        ctx = RepoContext(url="https://github.com/a/b", owner="a", repo="b")
        result = DevMindResult(task="test", repo_url=ctx.url)

        orch.run("test task", ctx, result, skip_review=True)

        # Reviewer should NOT have been called
        orch.reviewer.review.assert_not_called()


class TestStreamingBase:

    def test_streaming_flag_sets_on_agent(self):
        from devmind.agents.base import BaseAgent
        mock_client = MagicMock()
        agent = BaseAgent(mock_client, AgentRole.SCOUT)
        assert agent._stream is False
        agent.enable_streaming(True)
        assert agent._stream is True
        agent.enable_streaming(False)
        assert agent._stream is False
