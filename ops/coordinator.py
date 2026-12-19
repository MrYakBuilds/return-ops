"""Named handoffs. Business policy remains authoritative even on a bad model answer."""

import json
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict

ORDER = ("finance", "terms", "proof")
QUEUES = {"A": "reviewer", "B": "finance", "C": "policy", "D": "support"}
GUIDE = (
    "A means human approval review, B finance, C policy, D missing evidence. "
    "Only a blocked role requests escalation. If finance is blocked choose B. "
    "Otherwise if terms is blocked choose C. Otherwise if proof is blocked choose D. "
    "All three clear means A. Read the named reports. Output JSON with one route.\n"
    'finance clear, terms clear, proof clear -> {"route":"A"}\n'
    'finance blocked, terms clear, proof clear -> {"route":"B"}\n'
    'finance clear, terms blocked, proof clear -> {"route":"C"}\n'
    'finance clear, terms clear, proof blocked -> {"route":"D"}'
)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: Literal["A", "B", "C", "D"]


def local_lead(name):
    def predict(messages):
        payload = {
            "model": name,
            "stream": False,
            "think": False,
            "format": Proposal.model_json_schema(),
            "options": {"temperature": 0, "num_predict": 32},
            "messages": [
                {"role": "system", "content": GUIDE},
                {"role": "user", "content": json.dumps(messages)},
            ],
        }
        with httpx.Client(trust_env=False, timeout=15) as client:
            response = client.post("http://127.0.0.1:11434/api/chat", json=payload)
            response.raise_for_status()
            return json.loads(response.json()["message"]["content"])

    return predict


def coordinate(votes, predict):
    if set(votes) != set(ORDER) or any(v not in ("pass", "escalate") for v in votes.values()):
        return {"owner": "supervisor", "result": "incomplete", "proposed": None, "priority": None}
    named = {k: ("blocked" if votes[k] == "escalate" else "clear") for k in ORDER}
    expected = next((v for k, v in zip(ORDER, "BCD") if named[k] == "blocked"), "A")
    try:
        route = Proposal.model_validate(predict(dict(named))).route
    except (ValueError, TypeError, KeyError, httpx.HTTPError, TimeoutError):
        route = None
    return {
        "votes": named,
        "priority": expected,
        "proposed": route,
        "owner": QUEUES[expected],
        "result": "unavailable" if route is None else "agree" if route == expected else "override",
    }
