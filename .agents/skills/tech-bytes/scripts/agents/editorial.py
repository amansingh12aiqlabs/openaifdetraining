"""One combined editorial judge after all item agents finish."""
import json
from .prompts import REFERENCES


def execute(client, packet: dict) -> dict:
    prompt = ((REFERENCES / "judge.md").read_text(encoding="utf-8")
              + "\nFresh reviewer context. Return JSON only; use independent mode. "
              "Drop claims unsupported by this packet.\n" + json.dumps(packet))
    result = client.request(prompt, model=client.config.get("judge_model", client.config["model"]),
                            agent_id="editorial-judge")
    result["reviewer"] = "OpenAI / " + client.calls[-1]["model"]
    result["reviewer_mode"] = "independent"
    return result
