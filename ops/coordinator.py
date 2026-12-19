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


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["skip", "read_terms"]


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    result: Literal["flag", "clear"]


def local_lead(name):
    def query(schema, task, messages):
        payload = {
            "model": name,
            "stream": False,
            "think": False,
            "format": schema.model_json_schema(),
            "options": {"temperature": 0, "num_predict": 32},
            "messages": [
                {"role": "system", "content": task},
                {"role": "user", "content": json.dumps(messages)},
            ],
        }
        with httpx.Client(trust_env=False, timeout=15) as client:
            response = client.post("http://127.0.0.1:11434/api/chat", json=payload)
            response.raise_for_status()
            return json.loads(response.json()["message"]["content"])

    def predict(messages):
        return query(Proposal, GUIDE, messages)

    def investigate(messages):
        if "rows" in messages:
            return query(
                Finding,
                "Flag missing, conflicting or expired terms. Equal limits with the same requirements agree. Age equal to limit is valid. Output JSON.",
                messages,
            )
        return query(
            Lookup,
            "Choose read_terms once if a missed policy issue could change the route. Otherwise skip. The clause count is metadata only. Output JSON.",
            messages,
        )

    predict.investigate = investigate
    return predict


def audit_terms(investigate, votes, age, count, read, snapshot=None):
    """The only tool is a caller-supplied read of this claim's effective rule rows."""
    trace = {"age": age, "clauses": count, "reads": 0}
    try:
        action = Lookup.model_validate(
            investigate({"votes": dict(votes), "age": age, "clauses": count})
        ).action
        trace["action"] = action
        if action == "skip":
            return dict(trace, result="skipped")
        if count > 8:
            return dict(trace, result="overflow")
        trace["reads"] = 1
        rows = read()
        if len(rows) != count or (snapshot is not None and rows != snapshot):
            return dict(trace, result="changed")
        trace["refs"] = [r["ref"] for r in rows]
        finding = Finding.model_validate(investigate({"age": age, "rows": rows}))
        variants = {(r["days"], tuple(sorted(set(r["requires"])))) for r in rows}
        check = (
            "missing"
            if not rows
            else "conflict"
            if len(variants) != 1
            else "expired"
            if age > rows[0]["days"]
            else "valid"
        )
        return dict(
            trace,
            finding=finding.result,
            check=check,
            result=finding.result if check == "valid" else "flag",
        )
    except (ValueError, TypeError, KeyError, httpx.HTTPError, TimeoutError):
        return dict(trace, result="unavailable")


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
