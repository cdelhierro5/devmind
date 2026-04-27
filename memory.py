"""
Memory System
Persists DevMind context between runs on the same repository.
Stored as JSON files in ~/.devmind/memory/

What gets remembered:
- Repo architecture and patterns (from Scout)
- Previous tasks and their outcomes
- Coding conventions discovered
- Files that were created/modified
"""

import json
import hashlib
import os
from pathlib import Path
from dataclasses import dataclass, field, asdict
from typing import Optional
import time


MEMORY_DIR = Path.home() / ".devmind" / "memory"


@dataclass
class RepoMemory:
    """Persistent memory for a specific repository."""
    repo_url: str
    repo_hash: str
    language: str = ""
    architecture_notes: str = ""
    conventions: str = ""
    dependencies: list = field(default_factory=list)
    previous_tasks: list = field(default_factory=list)  # last 10
    files_touched: list = field(default_factory=list)
    last_updated: float = field(default_factory=time.time)

    def add_task(self, task: str, status: str, files_created: list):
        self.previous_tasks.append({
            "task": task,
            "status": status,
            "files": files_created,
            "timestamp": time.time(),
        })
        # Keep last 10
        self.previous_tasks = self.previous_tasks[-10:]
        self.files_touched = list(set(self.files_touched + files_created))[-50:]
        self.last_updated = time.time()

    def to_context_string(self) -> str:
        """Format memory as context for agents."""
        if not self.architecture_notes and not self.previous_tasks:
            return ""

        lines = ["## 🧠 DevMind Memory (previous runs on this repo)\n"]

        if self.architecture_notes:
            lines.append(f"### Architecture\n{self.architecture_notes[:500]}\n")

        if self.conventions:
            lines.append(f"### Conventions\n{self.conventions[:300]}\n")

        if self.previous_tasks:
            lines.append("### Previous tasks")
            for task in self.previous_tasks[-5:]:
                status_icon = "✅" if task["status"] == "done" else "❌"
                lines.append(f"- {status_icon} {task['task']}")
                if task.get("files"):
                    lines.append(f"  Files: {', '.join(task['files'][:3])}")
            lines.append("")

        if self.files_touched:
            lines.append(f"### Files previously modified\n{', '.join(self.files_touched[:10])}\n")

        return "\n".join(lines)


class MemoryManager:

    def __init__(self):
        MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    def _repo_hash(self, repo_url: str) -> str:
        return hashlib.md5(repo_url.encode()).hexdigest()[:12]

    def _memory_path(self, repo_url: str) -> Path:
        h = self._repo_hash(repo_url)
        return MEMORY_DIR / f"{h}.json"

    def load(self, repo_url: str) -> RepoMemory:
        path = self._memory_path(repo_url)
        if path.exists():
            try:
                data = json.loads(path.read_text())
                return RepoMemory(**data)
            except Exception:
                pass
        return RepoMemory(
            repo_url=repo_url,
            repo_hash=self._repo_hash(repo_url),
        )

    def save(self, memory: RepoMemory):
        path = self._memory_path(memory.repo_url)
        try:
            path.write_text(json.dumps(asdict(memory), indent=2))
        except Exception:
            pass

    def update_from_result(self, repo_url: str, result) -> RepoMemory:
        """Update memory after a successful run."""
        memory = self.load(repo_url)

        # Update architecture notes from Scout findings
        if result.scout_findings and not memory.architecture_notes:
            # Extract first section of Scout's findings
            lines = result.scout_findings.splitlines()
            memory.architecture_notes = "\n".join(lines[:15])

        # Extract conventions
        if result.scout_findings and "convention" in result.scout_findings.lower():
            for i, line in enumerate(result.scout_findings.splitlines()):
                if "convention" in line.lower():
                    memory.conventions = "\n".join(
                        result.scout_findings.splitlines()[i:i+8]
                    )
                    break

        # Track files created
        files_created = []
        if result.implementation:
            files_created = (
                list(result.implementation.files.keys()) +
                list(result.implementation.tests.keys())
            )

        memory.add_task(
            task=result.task,
            status=result.status.value,
            files_created=files_created,
        )

        if result.plan:
            memory.language = memory.language or "Python"

        self.save(memory)
        return memory

    def list_repos(self) -> list[dict]:
        """List all repos with stored memory."""
        repos = []
        for path in MEMORY_DIR.glob("*.json"):
            try:
                data = json.loads(path.read_text())
                repos.append({
                    "url": data.get("repo_url", "unknown"),
                    "tasks": len(data.get("previous_tasks", [])),
                    "last_updated": data.get("last_updated", 0),
                })
            except Exception:
                pass
        return sorted(repos, key=lambda x: x["last_updated"], reverse=True)

    def clear(self, repo_url: str) -> bool:
        path = self._memory_path(repo_url)
        if path.exists():
            path.unlink()
            return True
        return False


# Global singleton
memory_manager = MemoryManager()
