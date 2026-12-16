"""Section discovery finds story leads; it does not write candidates."""
from datetime import date

import newsletter as n
from .prompts import prompt


def task(section: str, context: dict) -> dict:
    sources = [s for s in context["catalog"]["sources"] if s["section"] == section]
    ids = {s["id"] for s in sources}
    return {"section": section, "issue": context["issue"], "window_days": context["window_days"],
            "engineering_since": str(n.engineering_cutoff(date.fromisoformat(context["issue"]))),
            "sources": sources,
            "providers": [p for p in context["catalog"]["providers"] if set(p["source_ids"]) & ids],
            "backlog": [i for i in context["backlog"].get("candidates", []) if i["source_id"] in ids],
            "approved_urls": context.get("approved_urls", []),
            "approved_keys": context.get("approved_keys", [])}


def execute(client, section: str, context: dict) -> dict:
    assignment = task(section, context)
    return client.request(prompt("discover-" + section, assignment), model=client.config["model"],
                          sources=assignment["sources"], agent_id="discover-" + section)
