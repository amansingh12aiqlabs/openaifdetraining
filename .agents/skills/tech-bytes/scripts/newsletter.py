"""Validate and render researched Tech Bytes candidates; stdlib only, no network."""
from __future__ import annotations

import argparse
from calendar import monthrange
from datetime import date, timedelta
import html
import json
from pathlib import Path
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit, unquote

CAPS = {"engineering": 3, "languages": 4, "ai": 5}
MINIMUMS = {"engineering": 3, "ai": 3}
HEADINGS = {"engineering": "Engineering", "languages": "Languages", "ai": "AI"}
TRACKING = {"fbclid", "gclid", "mc_cid", "mc_eid"}
CATALOG = Path(__file__).resolve().parents[1] / "references" / "sources.json"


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
        links = re.findall(r'\]\(\s*<?(https://[^\s)>]+)', visible)
        links += re.findall(r'^\s*\[[^\]]+\]:\s*<?(https://[^\s>]+)', visible, re.M)
        links += re.findall(r'<(https://[^\s>]+)>', visible)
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
                "score", "evidence", "evidence_url", "discovery_url", "discovery_evidence")
    if not isinstance(item, dict) or any(k not in item for k in required):
        raise ValueError("Candidate is missing required fields")
    source = sources.get(item["source_id"])
    if not source:
        raise ValueError("Unapproved source: " + str(item["source_id"]))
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
            "section": source["section"], "carried_over": item.get("carried_over", False)}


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
    sources = {s["id"]: s for s in catalog["sources"]}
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
            backlog.append({**item, "carried_over": True})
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
              "coverage": coverage, "selected": selected, "excluded": excluded,
              "backlog_count": len(backlog), "visible_word_count": word_count,
              "validation": "Structural checks only; human review of source support is required."}
    return {f"newsletters/{issue}.md": "\n".join(lines),
            f"reviews/{issue}.json": json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            "backlog.json": json.dumps({"issue": str(issue), "candidates": backlog}, indent=2, ensure_ascii=False) + "\n"}


def write_bundle(bundle: dict[str, str], folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=False)
    for relative, contents in bundle.items():
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates", required=True, type=Path)
    parser.add_argument("--history", required=True, type=Path)
    parser.add_argument("--issue", required=True, type=date.fromisoformat)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--catalog", type=Path, default=CATALOG)
    parser.add_argument("--window-days", type=int, default=7)
    args = parser.parse_args()
    try:
        data = json.loads(args.candidates.read_text(encoding="utf-8-sig"))
        catalog = json.loads(args.catalog.read_text(encoding="utf-8-sig"))
        bundle = build(data, catalog, args.history, args.issue, args.window_days)
        write_bundle(bundle, args.out)
    except (ValueError, OSError, KeyError, TypeError) as exc:
        parser.exit(2, f"Tech Bytes: {exc}\n")
    print(f"Prepared {args.out / ('newsletters/' + str(args.issue) + '.md')}")


if __name__ == "__main__":
    main()
