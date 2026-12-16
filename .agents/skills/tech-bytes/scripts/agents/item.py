"""One independently researched story per agent invocation."""
from datetime import date
import re
from urllib.parse import urlsplit

import newsletter as n
from .prompts import prompt

LEAD_FIELDS = ("source_id", "url", "discovery_url", "key", "kind", "date", "date_basis", "carried_over")
IDENTITY_FIELDS = ("source_id", "url", "discovery_url", "key", "carried_over")


def lead_from(candidate: dict) -> dict:
    return {key: candidate.get(key, False if key == "carried_over" else None) for key in LEAD_FIELDS}


def identity(lead: dict) -> str:
    # A safe stable filename, independent of title changes and filesystem punctuation.
    return n.digest({key: lead[key] for key in ("source_id", "key", "url")})[:24]


def validate_lead(lead: dict, sources: dict) -> dict:
    if not isinstance(lead, dict) or any(key not in lead for key in LEAD_FIELDS):
        raise ValueError("Discovery lead is missing required fields")
    source = sources.get(lead["source_id"])
    if source is None:
        raise ValueError("Discovery lead has an unapproved source")
    url, discovery = n.canonical(lead["url"]), n.canonical(lead["discovery_url"])
    if not n.within(discovery, source["url"]):
        raise ValueError("Lead discovery is outside its approved index")
    if source.get("repository_discovery"):
        parts = urlsplit(url)
        if parts.netloc != "github.com" or not re.fullmatch(r"/[a-z0-9_.-]+/[a-z0-9_.-]+", parts.path):
            raise ValueError("Repository lead must identify one GitHub repository")
    elif not any(n.within(url, prefix) for prefix in source["prefixes"]):
        raise ValueError("Lead is outside the approved source scope")
    if not isinstance(lead["key"], str) or not re.fullmatch(r"[a-z0-9][a-z0-9:._/-]{2,159}", lead["key"]):
        raise ValueError("Lead requires a stable identity key")
    if lead["kind"] not in (None, "article", "model-release", "model-comparison", "sdlc-case-study"):
        raise ValueError("Lead has an unsupported kind")
    if lead["date"] is not None:
        date.fromisoformat(lead["date"])
    if lead["date_basis"] not in (None, "published", "updated", "discovered") or type(lead["carried_over"]) is not bool:
        raise ValueError("Lead has invalid date basis or carryover flag")
    if lead["carried_over"] and any(lead[key] is None for key in ("date", "date_basis", "kind")):
        raise ValueError("Backlog leads must preserve their recorded date and kind")
    return {**lead, "url": url, "discovery_url": discovery}


def task(lead: dict, context: dict) -> dict:
    source = next(s for s in context["catalog"]["sources"] if s["id"] == lead["source_id"])
    prior = next((i for i in context["backlog"].get("candidates", [])
                  if i["key"] == lead["key"] and n.canonical(i["url"]) == lead["url"]), None)
    return {"agent_id": "item-" + identity(lead), "issue": context["issue"],
            "window_days": context["window_days"],
            "engineering_since": str(n.engineering_cutoff(date.fromisoformat(context["issue"]))),
            "source": source, "lead": lead, "backlog_entry": prior}


def execute(client, lead: dict, context: dict) -> dict:
    assignment = task(lead, context)
    return client.request(prompt("research-item", assignment), model=client.config["model"],
                          sources=[assignment["source"]], agent_id=assignment["agent_id"])


def validate_result(result: dict, lead: dict, context: dict) -> dict | None:
    if not isinstance(result, dict) or result.get("status") not in ("accepted", "rejected"):
        raise ValueError("Item agent must return accepted or rejected")
    if result["status"] == "rejected":
        if not isinstance(result.get("note"), str) or not result["note"].strip() or len(result["note"]) > 400:
            raise ValueError("Rejected item requires a concise evidence deficiency")
        if "candidate" in result:
            raise ValueError("Rejected item must not supply a candidate")
        return None
    candidate = n.check_candidate(result.get("candidate"), n.validate_catalog(context["catalog"]),
                                  date.fromisoformat(context["issue"]), context["window_days"])
    locked = LEAD_FIELDS if lead["carried_over"] else IDENTITY_FIELDS
    if any(candidate[key] != lead[key] for key in locked):
        raise ValueError("Item agent changed its assigned story identity, date or kind")
    return result["candidate"]
