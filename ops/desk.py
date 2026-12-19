"""Project 3. Supervised specialist graph and transactional human decisions."""

import json
from typing import Literal, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from pydantic import Field

from .coordinator import audit_terms, coordinate, local_lead
from .ledger import Claim, Conflict, Input, Order, balance, event, load, tx
from .policy import Query


class State(TypedDict, total=False):
    order: Order
    claim: Claim
    available: int
    policy: dict
    finance: dict
    proof: dict
    partner: dict
    plan: dict
    report: dict


class Review(Input):
    version: int = Field(gt=0, strict=True)
    decision: Literal["approved", "rejected"]
    reason: Literal["verified", "invalid_request", "customer_withdrew"]


class Supplement(Input):
    version: int = Field(gt=0, strict=True)
    kind: Literal["photo", "receipt"]


class Advice(Input):
    action: Literal["pass", "escalate", "inspect"]
    basis: Literal["clear", "incomplete", "exception"]


def local_model(name, lead_name=None):
    """Only structured findings go to a loopback endpoint. Responses are advisory."""

    def advise(role, facts):
        req = {
            "model": name,
            "stream": False,
            "format": Advice.model_json_schema(),
            "options": {"temperature": 0, "num_predict": 96},
            "messages": [
                {
                    "role": "system",
                    "content": f"You are the {role} reviewer. Escalate discrepancies or incomplete evidence. "
                    "Request inspect once to read the offered tool if needed. Pass only when clear. "
                    "After inspecting, choose pass or escalate. Output the required JSON.",
                },
                {"role": "user", "content": json.dumps(facts)},
            ],
        }
        with httpx.Client(trust_env=False, timeout=15) as client:
            response = client.post("http://127.0.0.1:11434/api/chat", json=req)
            response.raise_for_status()
            return json.loads(response.json()["message"]["content"])

    if lead_name:
        advise.lead = local_lead(lead_name)
    return advise


def query_for(o, c):
    return Query(
        market=o.market, category=o.category, reason=c.reason, filed=c.filed, question=c.reason
    )


def build_graph(book, advisor=None):
    def opinion(role, facts, clear, tool, read):
        if not advisor:
            return "pass" if clear else "escalate"
        try:
            result = Advice.model_validate(advisor(role, {**facts, "available_tool": tool}))
            if result.action == "inspect":
                facts["inspected"] = tool
                result = Advice.model_validate(advisor(role, {**facts, "observation": read()}))
            return (
                "pass" if clear and result.action == "pass" and result.basis == "clear" else "escalate"
            )
        except (ValueError, KeyError, TypeError, httpx.HTTPError, TimeoutError):
            return "unavailable"

    def finance(s):
        o, c = s["order"], s["claim"]
        result = {
            "paid": o.paid,
            "credited": o.credited,
            "available": s["available"],
            "requested": c.amount,
            "currency": o.currency,
            "shortfall": max(0, c.amount - s["available"]),
        }
        result["vote"] = opinion(
            "balance",
            result,
            not result["shortfall"],
            "reserved_total",
            lambda: {"prior_reservations": o.paid - o.credited - s["available"]},
        )
        return {"finance": result}

    def policy(s):
        o, c = s["order"], s["claim"]
        ruling = book.ask(query_for(o, c))
        age = (c.filed - o.delivered).days
        expired = ruling["days"] is not None and age > ruling["days"]
        view = {"age": age, "allowed": ruling["days"], "status": ruling["status"]}
        view["vote"] = opinion(
            "terms",
            view,
            not expired and ruling["status"] == "resolved",
            "rule_intervals",
            lambda: [
                {k: r[k] for k in ("start", "end", "days", "requires")} for r in ruling["citations"][:8]
            ],
        )
        return {
            "policy": ruling,
            "partner": {
                **view,
                "expired": expired,
            },
        }

    def evidence(s):
        missing = [name for name in s["policy"]["requires"] if not getattr(s["claim"], name)]
        view = {"missing": missing, "defined": s["policy"]["status"] == "resolved"}
        view["vote"] = opinion(
            "evidence",
            view,
            not missing and view["defined"],
            "evidence_flags",
            lambda: {
                "receipt": s["claim"].receipt,
                "photo": s["claim"].photo,
                "requires": s["policy"]["requires"],
            },
        )
        return {"proof": view}

    def supervise(s):
        f, p, e = s["finance"], s["partner"], s["proof"]
        issues = []
        if f["shortfall"]:
            issues.append("over_balance")
        if p["status"] != "resolved":
            issues.append("policy_" + p["status"])
        if p["expired"]:
            issues.append("outside_window")
        if e["missing"]:
            issues.append("missing_proof")
        votes = [a["vote"] for a in (f, p, e)]
        if "unavailable" in votes:
            issues.append("model_unavailable")
        elif not issues and "escalate" in votes:
            issues.append("model_dissent")
        plan = {"issues": issues, "queue": "exceptions" if issues else "review"}
        lead = getattr(advisor, "lead", None)
        if lead:
            verdict = coordinate(dict(zip(("finance", "terms", "proof"), votes)), lead)
            plan["coordination"] = verdict
            investigate = getattr(lead, "investigate", None)
            if investigate and verdict["priority"] in ("A", "D"):
                fields = {"ref", "start", "end", "days", "requires"}
                snapshot = sorted(
                    ({k: r[k] for k in fields} for r in s["policy"]["citations"]),
                    key=lambda r: r["ref"],
                )

                def read_terms():
                    _, rows = book.lookup(query_for(s["order"], s["claim"]))
                    return [
                        r.model_dump(mode="json", include=fields)
                        for r in sorted(rows, key=lambda r: r.ref)
                    ]

                trace = audit_terms(
                    investigate, verdict["votes"], p["age"], len(snapshot), read_terms, snapshot
                )
                verdict["inquiry"] = trace
                if trace["result"] not in ("skipped", "clear"):
                    issues.append("lead_terms_review")
                    plan["queue"] = "exceptions"
            if verdict["result"] != "agree" and not issues:
                issues.append("lead_review")
                plan["queue"] = "exceptions"
        return {"plan": plan}

    def handoff(s):
        reason = s["plan"]["issues"]
        queue = next(
            (
                team
                for code, team in [
                    ("over_balance", "finance"),
                    ("policy_conflict", "policy"),
                    ("policy_missing", "policy"),
                    ("outside_window", "policy"),
                    ("lead_terms_review", "policy"),
                    ("missing_proof", "support"),
                ]
                if code in reason
            ),
            "supervisor",
        )
        coordination = s["plan"].get("coordination")
        if coordination and reason == ["model_dissent"]:
            queue = coordination["owner"]
        return {"plan": {**s["plan"], "owner": queue}}

    def finish(s):
        return {
            "report": {
                **{k: s[k] for k in ("finance", "policy", "partner", "proof")},
                "mode": "local-model" if advisor else "rules",
                "owner": "reviewer",
                **s["plan"],
            }
        }

    g = StateGraph(State)
    for node in (finance, policy, evidence, supervise, handoff, finish):
        g.add_node(node.__name__, node)
    g.add_edge(START, "finance")
    g.add_edge(START, "policy")
    g.add_edge("policy", "evidence")
    g.add_edge(["finance", "evidence"], "supervise")
    g.add_conditional_edges(
        "supervise", lambda s: s["plan"]["queue"], {"exceptions": "handoff", "review": "finish"}
    )
    g.add_edge("handoff", "finish")
    g.add_edge("finish", END)
    return g.compile()


def detail(row):
    return {
        "case": {**json.loads(row["payload"]), **json.loads(row["evidence"])},
        "order": json.loads(row["original"]),
        "version": row["version"],
        "state": row["state"],
        "report": json.loads(row["report"]) if row["report"] else None,
    }


def change(db, shop, row, actor, state, report, extra):
    v = row["version"] + 1
    updated = db.execute(
        """UPDATE cases SET state=?,version=?,report=?
            WHERE shop=? AND cid=? AND version=?""",
        (state, v, json.dumps(report, ensure_ascii=False), shop, row["cid"], row["version"]),
    )
    if updated.rowcount != 1:
        raise Conflict("stale version")
    event(db, shop, row["cid"], v, actor, state, extra)
    return detail(load(db, shop, row["cid"]))


class Desk:
    def __init__(self, path, book, advisor=None):
        self.path, self.book = path, book
        self.graph = build_graph(book, advisor)

    def get(self, shop, cid):
        with tx(self.path) as db:
            item = detail(load(db, shop, cid))
            rows = db.execute(
                "SELECT version,actor,action,detail,stamp FROM events WHERE shop=? AND cid=? ORDER BY seq",
                (shop, cid),
            )
            item["events"] = [{**dict(r), "detail": json.loads(r["detail"])} for r in rows]
            return item

    def queue(self, shop, state=None, limit=100, after=""):
        with tx(self.path) as db:
            return [
                dict(r)
                for r in db.execute(
                    """SELECT cid,oid,state,version FROM cases
                WHERE shop=? AND (? IS NULL OR state=?) AND cid>? ORDER BY cid LIMIT ?""",
                    (shop, state, state, after, limit),
                )
            ]

    def analyze(self, shop, cid, actor, version):
        with tx(self.path) as db:
            row = load(db, shop, cid)
            if row["state"] in ("approved", "rejected") or row["version"] != version:
                raise Conflict("closed or stale case")
            o = Order.model_validate_json(row["original"])
            c = Claim.model_validate(detail(row)["case"])
            free = balance(db, shop, o)
        report = self.graph.invoke({"order": o, "claim": c, "available": free})["report"]
        with tx(self.path, True) as db:
            if free != balance(db, shop, o):
                raise Conflict("balance changed, rerun")
            return change(db, shop, row, actor, report["queue"], report, report)

    def supplement(self, shop, cid, actor, item):
        with tx(self.path, True) as db:
            row = load(db, shop, cid)
            if row["state"] != "exceptions" or row["version"] != item.version:
                raise Conflict("stale or closed case")
            if item.kind not in json.loads(row["report"])["proof"]["missing"]:
                raise Conflict("not a requested document")
            flags = {**json.loads(row["evidence"]), item.kind: True}
            db.execute(
                "UPDATE cases SET evidence=? WHERE shop=? AND cid=?", (json.dumps(flags), shop, cid)
            )
            return change(db, shop, row, actor, "new", None, item.model_dump())

    def decide(self, shop, cid, actor, review):
        with tx(self.path, True) as db:
            row = load(db, shop, cid)
            if row["state"] not in ("review", "exceptions") or row["version"] != review.version:
                raise Conflict("not reviewable or stale version")
            report = json.loads(row["report"])
            o = Order.model_validate_json(row["original"])
            c = Claim.model_validate_json(row["payload"])
            if review.decision == "approved":
                if review.reason != "verified" or report["issues"] or row["state"] != "review":
                    raise Conflict("resolve exceptions before approval")
                if self.book.ask(query_for(o, c)) != report["policy"]:
                    raise Conflict("terms changed, rerun")
                if c.amount > balance(db, shop, o):
                    raise Conflict("insufficient available amount, rerun")
            elif review.reason == "verified":
                raise Conflict("rejection reason required")
            return change(db, shop, row, actor, review.decision, report, review.model_dump())
