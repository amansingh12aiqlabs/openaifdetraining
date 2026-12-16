"""Validate and render researched Tech Bytes candidates; stdlib only, no network."""
from __future__ import annotations

import argparse
from calendar import monthrange
from datetime import date, timedelta
import html
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit, unquote

CAPS = {"engineering": 3, "languages": 4, "ai": 5}
MINIMUMS = {"engineering": 3, "ai": 3}
HEADINGS = {"engineering": "Engineering", "languages": "Languages", "ai": "AI"}
TRACKING = {"fbclid", "gclid", "mc_cid", "mc_eid"}
CATALOG = Path(__file__).resolve().parents[1] / "references" / "sources.json"
VERSION = "0.5.0"
SDLC_STAGES = ("requirements", "design", "coding", "review", "testing", "ci-cd", "deployment", "maintenance")


def validate_catalog(catalog: dict) -> dict:
    sources = {s["id"]: s for s in catalog["sources"]}
    if len(sources) != len(catalog["sources"]):
        raise ValueError("Duplicate catalog source IDs")
    for source in sources.values():
        if source["section"] not in CAPS:
            raise ValueError("Unknown source section")
        canonical(source["url"])
        for prefix in source["prefixes"]:
            canonical(prefix)
    providers = catalog.get("providers")
    if not isinstance(providers, list) or not providers:
        raise ValueError("Catalog requires an editable provider watchlist")
    ids = set()
    for provider in providers:
        if provider["id"] in ids or not provider.get("name") or not provider.get("source_ids"):
            raise ValueError("Invalid or duplicate provider watchlist entry")
        ids.add(provider["id"])
        for source_id in provider["source_ids"]:
            if source_id not in sources or sources[source_id]["section"] != "ai":
                raise ValueError("Provider watchlist must reference approved AI sources")
    return sources


def research_coverage(data: dict, catalog: dict, issue: date, window: int) -> dict:
    sources = validate_catalog(catalog)
    coverage = data.get("coverage", {})
    start = issue - timedelta(days=window - 1)
    for key in sources:
        row = coverage.get(key, {})
        if row.get("status") not in ("checked", "empty", "failed") or not row.get("note"):
            raise ValueError("Missing source coverage: " + key)
        if not start <= date.fromisoformat(row.get("observed_on", "")) <= issue:
            raise ValueError("Source coverage observation must be in the issue window: " + key)
        if row.get("ingestion") not in ("permitted", "blocked", "unknown") or not row.get("ingestion_note"):
            raise ValueError("Record ingestion status and basis for every source: " + key)
        if row["status"] != "failed" and row["ingestion"] != "permitted":
            raise ValueError("Unreadable or unverified ingestion must be reported as failed: " + key)
    stages = data.get("sdlc_coverage", {})
    for stage in SDLC_STAGES:
        row = stages.get(stage, {})
        if row.get("status") not in ("checked", "empty", "failed") or not row.get("note"):
            raise ValueError("Missing SDLC discovery coverage: " + stage)
        if not isinstance(row.get("source_ids"), list) or not row["source_ids"]:
            raise ValueError("Record searched or attempted sources for SDLC stage: " + stage)
        if any(key not in sources for key in row["source_ids"]):
            raise ValueError("SDLC discovery contains an unapproved source")
    providers = {}
    for provider in catalog["providers"]:
        rows = [coverage[key] for key in provider["source_ids"]]
        status = "failed" if any(r["status"] == "failed" for r in rows) else (
            "checked" if any(r["status"] == "checked" for r in rows) else "empty")
        providers[provider["id"]] = {"name": provider["name"], "status": status,
                                    "source_ids": provider["source_ids"],
                                    "notes": [r["note"] for r in rows]}
    return providers


def check_model_evidence(item: dict) -> None:
    kind = item.get("kind")
    if kind not in ("article", "model-release", "model-comparison", "sdlc-case-study"):
        raise ValueError("Candidate requires an explicit supported kind")
    if kind not in ("model-release", "model-comparison"):
        return
    details = item.get("model_evidence", {})
    if not isinstance(details, dict):
        raise ValueError("Model evidence must be an object")
    models = details.get("models", [])
    minimum = 2 if kind == "model-comparison" else 1
    if not isinstance(models, list) or len(models) < minimum:
        raise ValueError("Model evidence requires exact provider and version identities")
    for model in models:
        if not isinstance(model, dict) or any(not isinstance(model.get(k), str) or not model[k].strip() for k in ("provider", "version")):
            raise ValueError("Model evidence requires exact provider and version identities")
        if model["version"].strip().lower() in ("latest", "unknown", "not reported", "unspecified") or model["version"].lower().endswith("-latest"):
            raise ValueError("Model evidence requires an exact version, not a moving alias or unknown version")
    if len({(m["provider"], m["version"]) for m in models}) != len(models):
        raise ValueError("Comparison model versions must be distinct")
    if not isinstance(details.get("attribution"), str) or not details["attribution"].strip() or details.get("status") not in ("vendor", "independent", "mixed"):
        raise ValueError("Model evidence requires attribution and vendor/independent status")
    if not isinstance(details.get("caveats"), list) or not all(isinstance(c, str) and c.strip() for c in details["caveats"]):
        raise ValueError("Model evidence requires an explicit caveats list")
    if kind == "model-comparison":
        evaluation = details.get("evaluation", {})
        fields = ("benchmark", "dataset", "harness", "hardware", "settings")
        if not isinstance(evaluation, dict) or any(not isinstance(evaluation.get(k), str) or not evaluation[k].strip() for k in fields):
            raise ValueError("Comparison requires evaluation conditions; use 'not reported' for unknowns")
        if type(details.get("comparable")) is not bool:
            raise ValueError("Comparison must record setup compatibility")
        uncertain = not details["comparable"] or any(evaluation[k].strip().lower() == "not reported" for k in fields)
        if uncertain:
            qualifier = details.get("qualification")
            if not details["caveats"] or not isinstance(qualifier, str) or not qualifier.strip() or qualifier.lower() not in item["title"].lower():
                raise ValueError("Incomplete or incompatible comparisons need caveats and an explicit headline qualification")
    if re.search(r"\b(best model|universally best|best overall|beats all|outperforms all)\b", item["title"], re.I):
        raise ValueError("Unsupported universal model rankings are not allowed")


def canonical(url: str) -> str:
    if not isinstance(url, str) or re.search(r'[\s<>"\\\[\]()]', url):
        raise ValueError("URLs must be absolute HTTPS URLs with unsafe characters encoded")
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Only HTTPS URLs without credentials are allowed")
    if parsed.port not in (None, 443):
        raise ValueError("Nonstandard URL ports are not allowed")
    decoded = unquote(parsed.path)
    if any(p in (".", "..") for p in decoded.split("/")) or "\\" in decoded:
        raise ValueError("URL path traversal is not allowed")
    host = parsed.hostname.lower()
    path = parsed.path.rstrip("/")
    if host == "github.com":
        parts = path.split("/")
        if len(parts) >= 3:
            parts[1:3] = [p.lower() for p in parts[1:3]]
            if len(parts) == 3:
                parts[2] = parts[2].removesuffix(".git")
            path = "/".join(parts)
    if host == "arxiv.org":
        match = re.fullmatch(r"/(?:abs|pdf|html)/(\d{4}\.\d{4,5})(?:v\d+)?(?:\.pdf)?", path)
        if match:
            path = "/abs/" + match[1]
    query = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in TRACKING]
    return urlunsplit(("https", host, path, urlencode(sorted(query)), ""))


def within(url: str, prefix: str) -> bool:
    value, base = urlsplit(canonical(url)), urlsplit(canonical(prefix))
    return (value.netloc == base.netloc
            and (value.path == base.path or value.path.startswith(base.path + "/")))


def history_items(folder: Path) -> tuple[set[str], set[str]]:
    if not folder.is_dir():
        raise ValueError("History snapshot directory is missing; verify default-branch history first")
    urls, keys = set(), set()
    for path in folder.rglob("*.md"):
        text = path.read_text(encoding="utf-8-sig")
        visible = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        definition = r'^[ \t]{0,3}\[([^\]]+)\]:[ \t]*<?(https://[^\s>]+)[^\n]*$'
        normalize = lambda label: " ".join(label.lower().split())
        references = {normalize(label): url for label, url in re.findall(definition, visible, re.M)}
        body = re.sub(definition, "", visible, flags=re.M)
        links = re.findall(r'\]\(\s*<?(https://[^\s)>]+)', body)
        used = [ref or label for label, ref in re.findall(r'\[([^\]]+)\]\[([^\]]*)\]', body)]
        used += re.findall(r'\[([^\]]+)\](?![\[(])', body)
        links += [references[normalize(label)] for label in used if normalize(label) in references]
        links += re.findall(r'<(https://[^\s>]+)>', body)
        found = set()
        for link in links:
            try:
                found.add(canonical(html.unescape(link)))
            except ValueError:
                continue
        urls.update(found)
        for raw in re.findall(r"<!-- tech-bytes: (.*?) -->", text):
            try:
                meta = json.loads(raw)
                if canonical(meta["url"]) in found:
                    keys.add(meta["key"])
            except (ValueError, KeyError, TypeError):
                continue
    return urls, keys


def check_candidate(item: dict, sources: dict, issue: date, window: int) -> dict:
    required = ("source_id", "title", "url", "key", "date", "date_basis", "observed_on",
                "score", "evidence", "evidence_url", "discovery_url", "discovery_evidence", "learning")
    if not isinstance(item, dict) or any(k not in item for k in required):
        raise ValueError("Candidate is missing required fields")
    source = sources.get(item["source_id"])
    if not source:
        raise ValueError("Unapproved source: " + str(item["source_id"]))
    title = item["title"]
    if not isinstance(title, str):
        raise ValueError("Headline must be a string")
    check_model_evidence(item)
    section = source["section"]
    if item["kind"] == "sdlc-case-study":
        stages = item.get("sdlc_stages")
        if not isinstance(stages, list) or not stages or any(s not in SDLC_STAGES for s in stages):
            raise ValueError("SDLC case studies require qualifying stages")
        if not isinstance(item.get("implementation_evidence"), str) or not item["implementation_evidence"].strip():
            raise ValueError("SDLC case studies require source-grounded implementation evidence")
        section = "engineering"
    elif item["kind"].startswith("model-") and section != "ai":
        raise ValueError("Model releases and comparisons belong in AI")
    title = item["title"]
    if (not isinstance(title, str) or not title.strip() or len(title) > 110
            or len(title.split()) > 14 or any(ord(c) < 32 for c in title)):
        raise ValueError("Headline must be a single line of at most 14 words / 110 characters")
    if not re.fullmatch(r"[a-z0-9][a-z0-9:._/-]{2,159}", item["key"]):
        raise ValueError("Identity key must be a stable lowercase identifier")
    if type(item["score"]) not in (int, float) or not 0 <= item["score"] <= 100:
        raise ValueError("Score must be between 0 and 100")
    if type(item.get("carried_over", False)) is not bool:
        raise ValueError("carried_over must be a boolean")
    if not isinstance(item["learning"], str) or not item["learning"].strip() or len(item["learning"]) > 400:
        raise ValueError("learning must explain a concrete engineering takeaway in at most 400 characters")
    for field in ("evidence", "discovery_evidence"):
        if not isinstance(item[field], str) or not item[field].strip() or len(item[field].split()) > 25:
            raise ValueError(field + " must contain a short supporting excerpt (at most 25 words)")
    url, discovery, evidence = (canonical(item[k]) for k in ("url", "discovery_url", "evidence_url"))
    if not within(discovery, source["url"]):
        raise ValueError("Discovery URL must be inside the approved source index")
    if source.get("repository_discovery"):
        parts = urlsplit(url).path.strip("/").split("/")
        if (urlsplit(url).netloc != "github.com" or len(parts) != 2
                or not all(re.fullmatch(r"[a-z0-9_.-]+", p) for p in parts)):
            raise ValueError("Trending items must link directly to a GitHub repository")
        if item["key"] != "repo:" + "/".join(parts):
            raise ValueError("Trending repository key must match its owner/name")
        ep = urlsplit(evidence)
        expected = "/" + "/".join(parts) + "/"
        if (ep.netloc not in ("github.com", "raw.githubusercontent.com")
                or not ep.path.lower().startswith(expected)
                or not re.fullmatch(r"readme(?:\.[a-z0-9]+)?", ep.path.rsplit("/", 1)[-1], re.I)):
            raise ValueError("Repository evidence must be that repository's README")
    else:
        if not any(within(url, prefix) for prefix in source["prefixes"]):
            raise ValueError("Article is outside the approved source scope")
        if evidence != url:
            raise ValueError("Article evidence must refer to the linked article")
    if source.get("require_discovery") and urlsplit(discovery).path != urlsplit(canonical(source["url"])).path:
        raise ValueError("Use the exact approved index for this source's discovery")
    published, observed = date.fromisoformat(item["date"]), date.fromisoformat(item["observed_on"])
    start = issue - timedelta(days=window - 1)
    if published > issue or observed > issue or observed < start or published > observed:
        raise ValueError("Evidence dates must not be future-dated and observation must be in the issue window")
    if item["date_basis"] not in ("published", "updated", "discovered"):
        raise ValueError("Unsupported date basis")
    if item["date_basis"] == "discovered" and (not source.get("repository_discovery") or published != observed):
        raise ValueError("Only a repository observed on Trending may use its discovery date")
    if item["source_id"] == "arxiv-ai" and "preprint" not in title.lower():
        raise ValueError("An arXiv headline must identify the work as a preprint")
    return {**item, "url": url, "evidence_url": evidence, "discovery_url": discovery,
            "section": section, "carried_over": item.get("carried_over", False)}


def escape_title(title: str) -> str:
    text = html.escape(title, quote=False)
    return re.sub(r"([\\`*_{}\[\]()#!|])", r"\\\1", text)


def engineering_cutoff(issue: date) -> date:
    """Six calendar months before the issue, clamping to a valid month-end day."""
    year, month_index = divmod(issue.year * 12 + issue.month - 1 - 6, 12)
    month = month_index + 1
    return date(year, month, min(issue.day, monthrange(year, month)[1]))


def build(data: dict, catalog: dict, history: Path, issue: date, window: int = 7) -> dict[str, str]:
    if not 1 <= window <= 28:
        raise ValueError("Window must be between 1 and 28 days")
    if not re.fullmatch(r"[0-9a-f]{40,64}", data.get("history_revision", "")):
        raise ValueError("Record the verified default-branch commit SHA")
    sources = validate_catalog(catalog)
    provider_coverage = research_coverage(data, catalog, issue, window)
    coverage = data.get("coverage", {})
    for key in sources:
        status = coverage.get(key, {})
        if status.get("status") not in ("checked", "empty", "failed") or not status.get("note"):
            raise ValueError("Missing source coverage: " + key)
    candidates = [check_candidate(i, sources, issue, window) for i in data["candidates"]]
    if any(coverage[i["source_id"]]["status"] != "checked" for i in candidates):
        raise ValueError("Candidates require a source marked checked, not failed or empty")
    # Limit the total exact excerpts retained from each page across the whole bundle.
    quoted = {}
    for item in candidates:
        for field, url_field in (("evidence", "evidence_url"), ("discovery_evidence", "discovery_url")):
            quoted.setdefault(item[url_field], set()).add(item[field])
    if any(sum(len(s.split()) for s in excerpts) > 25 for excerpts in quoted.values()):
        raise ValueError("Combined exact excerpts exceed 25 words for a source page")
    seen_urls, seen_keys = history_items(history)
    selected, backlog, excluded = [], [], []
    counts = dict.fromkeys(CAPS, 0)
    languages = set()
    start = issue - timedelta(days=window - 1)
    engineering_start = engineering_cutoff(issue)
    for item in sorted(candidates, key=lambda i: (-i["score"], i["url"])):
        reason = None
        eligible_since = (engineering_start if item["section"] == "engineering"
                          else issue - timedelta(days=27) if item["carried_over"] else start)
        if item["url"] in seen_urls or item["key"] in seen_keys:
            reason = "already approved or duplicate candidate"
        elif date.fromisoformat(item["date"]) < eligible_since:
            reason = "outside freshness window"
        if reason:
            excluded.append({"url": item["url"], "key": item["key"], "reason": reason})
            continue
        seen_urls.add(item["url"])
        seen_keys.add(item["key"])
        section = item["section"]
        if counts[section] >= CAPS[section] or (section == "languages" and item["source_id"] in languages):
            backlog.append(item)
            continue
        selected.append(item)
        counts[section] += 1
        if section == "languages":
            languages.add(item["source_id"])
    if not selected:
        raise ValueError("No eligible headlines; no issue was written")
    shortages = [f"{HEADINGS[section]} {counts[section]}/{minimum}"
                 for section, minimum in MINIMUMS.items() if counts[section] < minimum]
    if shortages:
        raise ValueError("Minimum coverage not met: " + ", ".join(shortages)
                         + ". Research more approved sources; no issue was written.")
    lines = ["# Tech Bytes", "", issue.isoformat(), ""]
    for section, heading in HEADINGS.items():
        items = [i for i in selected if i["section"] == section]
        if not items:
            continue
        lines += ["## " + heading, ""]
        for item in items:
            meta = json.dumps({"key": item["key"], "url": item["url"]}, ensure_ascii=True).replace("--", "\\u002d\\u002d")
            lines += [f'- [{escape_title(item["title"])}](<{item["url"]}>)',
                      "<!-- tech-bytes: " + meta + " -->"]
        lines.append("")
    word_count = 3 + sum(len(h.split()) for s, h in HEADINGS.items() if counts[s]) + sum(len(i["title"].split()) for i in selected)
    if word_count > 200:
        raise ValueError("Newsletter exceeds the 200-word limit")
    report = {"issue": str(issue), "window_days": window, "history_revision": data["history_revision"],
              "engineering_since": str(engineering_start), "minimum_counts": dict(MINIMUMS),
              "section_counts": counts,
              "coverage": coverage, "provider_coverage": provider_coverage,
              "sdlc_coverage": data["sdlc_coverage"], "selected": selected, "excluded": excluded,
              "reserves": backlog, "research_findings": data.get("research_findings", []),
              "backlog_count": len(backlog), "visible_word_count": word_count,
              "validation": "Structural checks only; human review of source support is required."}
    return {f"newsletters/{issue}.md": "\n".join(lines),
            f"reviews/{issue}.json": json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            "backlog.json": json.dumps({"issue": str(issue), "candidates": [{**i, "carried_over": True} for i in backlog]}, indent=2, ensure_ascii=False) + "\n"}


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                    separators=(",", ":")).encode("utf-8")).hexdigest()


def prepare_review(data: dict, catalog: dict, history: Path, issue: date, window: int = 7) -> dict:
    if any(path.stem == str(issue) for path in history.rglob("*.md")):
        raise ValueError("This issue is already approved; automatic reruns only replace unapproved drafts")
    bundle = build(data, catalog, history, issue, window)
    report = json.loads(bundle[f"reviews/{issue}.json"])
    eligible = report["selected"] + report["reserves"]
    snapshot = {p.relative_to(history).as_posix(): p.read_text(encoding="utf-8-sig")
                for p in sorted(history.rglob("*.md"))}
    packet = {"version": VERSION, "issue": str(issue), "window_days": window,
              "inputs_sha256": digest({"data": data, "catalog": catalog, "history": snapshot}),
              "history_revision": data["history_revision"], "approved_history": snapshot,
              "coverage": data["coverage"], "candidates": eligible,
              "provider_coverage": report["provider_coverage"], "sdlc_coverage": data["sdlc_coverage"],
              "research_findings": report["research_findings"],
              "excluded": report["excluded"],
              "proposed_markdown": bundle[f"newsletters/{issue}.md"],
              "requirements": {"minimums": MINIMUMS, "caps": CAPS,
                               "engineering_since": str(engineering_cutoff(issue))}}
    packet["packet_sha256"] = digest(packet)
    return packet


def finalize(data: dict, catalog: dict, history: Path, issue: date, judge: dict, window: int = 7) -> dict[str, str]:
    packet = prepare_review(data, catalog, history, issue, window)
    if not isinstance(judge, dict):
        raise ValueError("Judge response must be a JSON object")
    if judge.get("packet_sha256") != packet["packet_sha256"]:
        raise ValueError("Judge review is missing or stale for these candidates, history, or sources")
    if (type(judge.get("review_pass")) is not int or judge["review_pass"] != 1
            or judge.get("reviewer_mode") not in ("independent", "self-review")):
        raise ValueError("Record exactly one LLM review pass and its actual reviewer mode")
    if not isinstance(judge.get("reviewer"), str) or not judge["reviewer"].strip():
        raise ValueError("Record the LLM reviewer identity; do not fabricate a model name")
    eligible = {i["key"]: i for i in packet["candidates"]}
    rows = judge.get("items")
    if not isinstance(rows, list) or len(rows) != len(eligible):
        raise ValueError("Judge must review every eligible candidate, including overflow")
    kept, reviewed, rejected = [], set(), []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Every judge item must be a JSON object")
        key = row.get("key")
        if key not in eligible or key in reviewed:
            raise ValueError("Judge returned an unknown or repeated identity")
        reviewed.add(key)
        if row.get("verdict") not in ("keep", "drop") or type(row.get("duplicate")) is not bool:
            raise ValueError("Judge must provide keep/drop and a duplicate flag for each candidate")
        if not isinstance(row.get("note"), str) or not row["note"].strip() or len(row["note"]) > 400:
            raise ValueError("Each judge finding needs a brief editorial note, at most 400 characters")
        scores = row.get("scores", {})
        dimensions = ("grounding", "relevance", "learning_value", "specificity")
        if not isinstance(scores, dict) or any(type(scores.get(d)) is not int or not 1 <= scores[d] <= 5 for d in dimensions):
            raise ValueError("Judge scores must be integers from 1 to 5 on every dimension")
        if row["verdict"] == "drop":
            rejected.append({"key": key, "reason": row["note"]})
            continue
        if row["duplicate"] or scores["grounding"] != 5 or any(scores[d] < 4 for d in dimensions):
            raise ValueError("Judge kept an item below the quality threshold or marked as a duplicate")
        if not isinstance(row.get("title"), str) or not row["title"].strip():
            raise ValueError("Kept items require the exact final headline approved by the judge")
        kept.append({**eligible[key], "title": row["title"], "score": sum(scores[d] for d in dimensions)})
    bundle = build({**data, "candidates": kept}, catalog, history, issue, window)
    path = f"reviews/{issue}.json"
    report = json.loads(bundle[path])
    report["excluded"] = packet["excluded"] + report["excluded"]
    report.update({"version": VERSION, "judge": judge, "judge_rejected": rejected,
                   "newsletter_sha256": hashlib.sha256(bundle[f"newsletters/{issue}.md"].encode("utf-8")).hexdigest(),
                   "validation": "Counts and source structure passed; one LLM editorial review completed. Human approval still required."})
    bundle[path] = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    return bundle


def atomic_text(path: Path, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(contents)
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def write_bundle(bundle: dict[str, str], folder: Path) -> None:
    """Replace only a managed, same-issue draft; validation happens before any write."""
    issue_paths = [p for p in bundle if re.fullmatch(r"newsletters/\d{4}-\d{2}-\d{2}\.md", p)]
    if len(issue_paths) != 1:
        raise ValueError("A draft bundle must contain exactly one dated newsletter")
    issue = Path(issue_paths[0]).stem
    expected = {f"newsletters/{issue}.md", f"reviews/{issue}.json", "backlog.json"}
    if set(bundle) != expected:
        raise ValueError("Unexpected paths in draft bundle")
    if folder.is_symlink():
        raise ValueError("Output directory cannot be a symlink")
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / ".tech-bytes.lock"
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        existing = set()
        for path in folder.rglob("*"):
            if path.is_symlink():
                raise ValueError("Draft output cannot contain symlinks")
            if path.is_file() and path != lock:
                existing.add(path.relative_to(folder).as_posix())
        if existing and existing != expected:
            raise ValueError("Output contains unrelated files or a different issue; it was not overwritten")
        if existing:
            previous_report = json.loads((folder / f"reviews/{issue}.json").read_text(encoding="utf-8"))
            if previous_report.get("issue") != issue or "history_revision" not in previous_report:
                raise ValueError("Existing folder is not a recognized Tech Bytes draft")
        previous = {p: (folder / p).read_text(encoding="utf-8") if (folder / p).exists() else None for p in bundle}
        written = []
        try:
            for relative, contents in bundle.items():
                atomic_text(folder / relative, contents)
                written.append(relative)
        except OSError:
            for relative in reversed(written):
                if previous[relative] is None:
                    (folder / relative).unlink()
                else:
                    atomic_text(folder / relative, previous[relative])
            raise
    finally:
        lock.unlink()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"Tech Bytes {VERSION}")
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--issue", required=True, type=date.fromisoformat)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare-review", type=Path, help="Write an LLM review packet, not a final newsletter")
    mode.add_argument("--judge", type=Path, help="Finalize with the one-pass LLM judge JSON")
    parser.add_argument("--out", type=Path, help="Stable draft directory, reused for reruns of the same issue")
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--window-days", type=int, default=7)
    args = parser.parse_args()
    try:
        data = json.loads(args.candidates.read_text(encoding="utf-8-sig"))
        catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
        if args.prepare_review:
            if args.out:
                raise ValueError("Use --prepare-review without --out; no final draft exists before judging")
            destination = args.prepare_review.resolve()
            history = args.history.resolve()
            if (destination in (args.candidates.resolve(), args.catalog.resolve(), history)
                    or history in destination.parents):
                raise ValueError("Review packet must not overwrite its inputs or approved history")
            packet = prepare_review(data, catalog, args.history, args.issue, args.window_days)
            atomic_text(args.prepare_review, json.dumps(packet, indent=2, ensure_ascii=False) + "\n")
            print(f"Review packet ready: {args.prepare_review}; final newsletter not yet created")
            return
        if not args.out:
            raise ValueError("--judge requires --out")
        output, history = args.out.resolve(), args.history.resolve()
        if output == history or output in history.parents or history in output.parents:
            raise ValueError("Draft output must not overlap approved history")
        judge = json.loads(args.judge.read_text(encoding="utf-8-sig"))
        bundle = finalize(data, catalog, args.history, args.issue, judge, args.window_days)
        write_bundle(bundle, args.out)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f"Tech Bytes: {exc}\n")
    print(f"Prepared {args.out / ('newsletters/' + str(args.issue) + '.md')}")


if __name__ == "__main__":
    main()
