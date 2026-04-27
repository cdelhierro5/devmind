"""
Web Search Tool
Real web search for Scout agent using DuckDuckGo Instant Answer API.
No API key required — works out of the box.

Falls back gracefully if network is unavailable.
"""

import json
import urllib.request
import urllib.parse
import urllib.error
import re
from typing import Optional


def search(query: str, max_results: int = 5) -> list[dict]:
    """
    Search the web using DuckDuckGo.
    Returns list of {title, url, snippet} dicts.
    No API key needed.
    """
    try:
        # DuckDuckGo HTML search (scraping-free, no key needed)
        encoded = urllib.parse.urlencode({"q": query, "format": "json", "no_html": "1"})
        url = f"https://api.duckduckgo.com/?{encoded}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "DevMind/1.0 (AI dev tool)"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read())

        results = []

        # Abstract (main answer)
        if data.get("AbstractText"):
            results.append({
                "title": data.get("Heading", query),
                "url": data.get("AbstractURL", ""),
                "snippet": data["AbstractText"][:400],
            })

        # Related topics
        for topic in data.get("RelatedTopics", [])[:max_results]:
            if isinstance(topic, dict) and topic.get("Text"):
                results.append({
                    "title": topic.get("Text", "")[:80],
                    "url": topic.get("FirstURL", ""),
                    "snippet": topic.get("Text", "")[:300],
                })

        return results[:max_results]

    except Exception:
        return []


def search_library_docs(library: str, topic: str) -> str:
    """
    Search for documentation about a specific library and topic.
    Returns formatted text for Scout to include in findings.
    """
    queries = [
        f"{library} {topic} python documentation",
        f"{library} {topic} example",
        f"how to {topic} {library}",
    ]

    all_results = []
    for q in queries[:2]:
        results = search(q, max_results=3)
        all_results.extend(results)

    if not all_results:
        return f"No web results found for {library} {topic}."

    lines = [f"### Web search: {library} — {topic}\n"]
    seen_urls = set()
    for r in all_results[:4]:
        if r["url"] in seen_urls:
            continue
        seen_urls.add(r["url"])
        lines.append(f"**{r['title']}**")
        if r["snippet"]:
            lines.append(r["snippet"])
        if r["url"]:
            lines.append(f"Source: {r['url']}")
        lines.append("")

    return "\n".join(lines)


def search_best_practices(task: str, language: str) -> str:
    """
    Search for best practices relevant to the task.
    """
    query = f"best practices {task} {language} 2024"
    results = search(query, max_results=4)

    if not results:
        return ""

    lines = [f"### Best practices: {task}\n"]
    for r in results[:3]:
        if r["snippet"]:
            lines.append(f"- {r['snippet'][:200]}")

    return "\n".join(lines)


def extract_libraries_from_task(task: str, dependencies: list[str]) -> list[str]:
    """
    Identify which libraries are relevant to the task.
    Used by Scout to decide what to search for.
    """
    # Libraries mentioned in task
    common_libs = [
        "redis", "celery", "sqlalchemy", "fastapi", "flask", "django",
        "pytest", "pydantic", "httpx", "requests", "asyncio", "aiohttp",
        "jwt", "oauth", "stripe", "sendgrid", "boto3", "pandas", "numpy",
    ]

    task_lower = task.lower()
    mentioned = [lib for lib in common_libs if lib in task_lower]

    # Also include libs from dependencies that seem relevant
    dep_relevant = [
        dep for dep in dependencies
        if any(word in dep.lower() for word in task_lower.split())
    ][:3]

    return list(set(mentioned + dep_relevant))[:4]
