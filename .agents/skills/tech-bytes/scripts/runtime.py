"""Shared orchestration; adapters own model, research and repository access."""
from __future__ import annotations

from datetime import date
from concurrent.futures import ThreadPoolExecutor
import copy
import json
from pathlib import Path
from typing import Protocol
from uuid import uuid4

import newsletter as n
from agents import discovery, item as item_agent


class Runtime(Protocol):
    max_workers: int
    def discover(self, section: str, context: dict) -> dict: ...
    def research_item(self, lead: dict, context: dict) -> dict: ...
    def judge(self, packet: dict) -> dict: ...


class Repository(Protocol):
    def snapshot(self, destination: Path) -> dict: ...
    def verify_revision(self, revision: str) -> None: ...


def editorial_context(catalog: dict, issue: date, history: Path, revision: str,
                      backlog: dict, window: int = 7) -> dict:
    urls, keys = n.history_items(history)
    return {"issue": str(issue), "window_days": window, "catalog": catalog,
            "history_revision": revision, "backlog": backlog,
            "approved_urls": sorted(urls), "approved_keys": sorted(keys)}


def collect(runtime: Runtime, context: dict, artifacts: Path | None = None) -> dict:
    """Discover leads, then fan out one isolated agent task per story and join once."""
    data = {"history_revision": context["history_revision"], "coverage": {},
            "sdlc_coverage": {}, "candidates": []}
    sources = n.validate_catalog(context["catalog"])
    manifest = {"status": "researching", "items": [], "findings": []}
    leads = []

    def save(path, value):
        if artifacts is not None:
            n.atomic_text(artifacts / path, json.dumps(value, indent=2, ensure_ascii=False) + "\n")

    for section in n.CAPS:
        save(f"discovery/{section}/task.json", discovery.task(section, context))
        result = runtime.discover(section, copy.deepcopy(context))
        save(f"discovery/{section}/result.json", result)
        expected = {s["id"] for s in sources.values() if s["section"] == section}
        if set(result.get("coverage", {})) != expected:
            raise ValueError(f"{section}: discovery must report every assigned source exactly once")
        if "candidates" in result or not isinstance(result.get("leads"), list):
            raise ValueError(f"{section}: discovery returns leads, not combined candidate documents")
        for raw in result["leads"]:
            lead = item_agent.validate_lead(raw, sources)
            if lead["source_id"] not in expected:
                raise ValueError(f"{section}: lead came from another section's source assignment")
            if result["coverage"][lead["source_id"]]["status"] != "checked":
                raise ValueError("Leads require a checked source")
            leads.append(lead)
        data["coverage"].update(result["coverage"])
        if section == "engineering":
            data["sdlc_coverage"] = result.get("sdlc_coverage", {})
    n.research_coverage(data, context["catalog"], date.fromisoformat(context["issue"]), context["window_days"])
    prior = {(i["key"], n.canonical(i["url"]), i["date"])
             for i in context["backlog"].get("candidates", [])}
    seen_urls, seen_keys = set(context.get("approved_urls", [])), set(context.get("approved_keys", []))
    unique = []
    for lead in leads:
        if lead["carried_over"] and (lead["key"], lead["url"], lead["date"]) not in prior:
            raise ValueError("Research invented a backlog identity or changed its original date")
        if lead["url"] in seen_urls or lead["key"] in seen_keys:
            manifest["findings"].append({"key": lead["key"], "status": "skipped", "note": "Approved or duplicate discovery lead"})
            continue
        seen_urls.add(lead["url"])
        seen_keys.add(lead["key"])
        unique.append(lead)
        manifest["items"].append({"id": item_agent.identity(lead), "key": lead["key"]})
        save(f"items/{item_agent.identity(lead)}/task.json", item_agent.task(lead, context))
    save("manifest.json", manifest)

    def investigate(lead):
        task_id = item_agent.identity(lead)
        try:
            result = runtime.research_item(copy.deepcopy(lead), copy.deepcopy(context))
            save(f"items/{task_id}/result.json", result)
            candidate = item_agent.validate_result(result, lead, context)
            return candidate, {"key": lead["key"], "status": result["status"], "note": result.get("note", "Evidence collected; editorial judgment pending")}
        except Exception as exc:
            # Preserve separate failure evidence, without request/credential-bearing error text.
            save(f"items/{task_id}/error.json", {"status": "failed", "error_type": type(exc).__name__})
            raise

    workers = getattr(runtime, "max_workers", 1)
    if type(workers) is not int or not 1 <= workers <= 8:
        raise ValueError("max_workers must be an integer from 1 to 8")
    try:
        if workers == 1:
            results = [investigate(lead) for lead in unique]
        else:
            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="tech-bytes-item") as pool:
                # map preserves discovery order even when agents finish out of order.
                results = list(pool.map(investigate, unique))
        for candidate, finding in results:
            manifest["findings"].append(finding)
            if candidate is not None:
                data["candidates"].append(candidate)
        manifest["status"] = "complete"
    except Exception:
        manifest["status"] = "failed"
        raise
    finally:
        save("manifest.json", manifest)
    rejections = [finding for finding in manifest["findings"] if finding["status"] != "accepted"]
    if rejections:
        data["research_findings"] = rejections
    return data


def review_and_finalize(runtime: Runtime, data: dict, catalog: dict, history: Path,
                        issue: date, work: Path, window: int = 7) -> dict[str, str]:
    packet = n.prepare_review(data, catalog, history, issue, window)
    n.atomic_text(work / "review-packet.json", json.dumps(packet, indent=2) + "\n")
    # Exactly one call. A failure is a blocker; never retry or synthesize a pass.
    judgment = runtime.judge(packet)
    n.atomic_text(work / "judge.json", json.dumps(judgment, indent=2) + "\n")
    return n.finalize(data, catalog, history, issue, judgment, window)


class CodexFiles:
    """Host bridge: discovery files, one result per item, and the saved judge.

    No credentials or network client. The skill supplies host tools and optional agents.
    This adapter is also useful for reproducible offline parity tests.
    """
    def __init__(self, folder: Path):
        self.folder = folder
        self.max_workers = 1

    def discover(self, section: str, context: dict) -> dict:
        return json.loads((self.folder / "discovery" / section / "result.json").read_text(encoding="utf-8-sig"))

    def research_item(self, lead: dict, context: dict) -> dict:
        return json.loads((self.folder / "items" / item_agent.identity(lead) / "result.json").read_text(encoding="utf-8-sig"))

    def judge(self, packet: dict) -> dict:
        return json.loads((self.folder / "judge.json").read_text(encoding="utf-8-sig"))


def run(runtime: Runtime, repository: Repository, catalog: dict, issue: date,
        work: Path, window: int = 7, prepare_only: bool = False) -> Path:
    n.validate_catalog(catalog)
    work.mkdir(parents=True, exist_ok=True)
    lock = work / ".run.lock"
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        # Fresh history folder per invocation, never reuse a potentially stale snapshot.
        import tempfile
        with tempfile.TemporaryDirectory(prefix="history-", dir=work) as tmp:
            history = Path(tmp)
            snapshot = repository.snapshot(history)
            context = editorial_context(catalog, issue, history, snapshot["revision"], snapshot["backlog"], window)
            # Keep each invocation's task/results separate from older output files.
            research = work / "research" / uuid4().hex
            data = collect(runtime, context, research)
            n.atomic_text(work / "candidates.json", json.dumps(data, indent=2) + "\n")
            if prepare_only:
                packet = n.prepare_review(data, catalog, history, issue, window)
                repository.verify_revision(snapshot["revision"])
                path = work / "review-packet.json"
                n.atomic_text(path, json.dumps(packet, indent=2) + "\n")
                return path
            bundle = review_and_finalize(runtime, data, catalog, history, issue, work, window)
            repository.verify_revision(snapshot["revision"])
            n.write_bundle(bundle, work / "draft")
            path = work / "draft" / f"newsletters/{issue}.md"
            if path.read_text(encoding="utf-8") != bundle[f"newsletters/{issue}.md"]:
                raise ValueError("Draft readback differs from finalized Markdown")
            return path
    finally:
        lock.unlink()
