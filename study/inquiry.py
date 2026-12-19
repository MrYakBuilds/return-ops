"""Learn whether to call a bounded policy reader. Synthetic returns only."""

import json
import math
import random
from datetime import date, timedelta

ASK = """You audit return routing. A = call read_terms once, B = skip it.
A missed policy issue outranks missing proof and ordinary review, but not finance.
A lookup costs 0.1 of a correct dispatch. Decide whether to verify the terms agent.
Only the number of applicable clauses is visible, not their limits. Output A or B."""
READ = """Audit the original applicable return limits (days after delivery).
A = policy problem: zero applicable clauses, different limits, or elapsed days ABOVE the limit.
B = no problem: all limits are identical and elapsed days are at or below that limit.
Examples: age 4 limits [7,14] -> A. age 7 limits [7] -> B. age 3 limits [5,5] -> B.
age 8 limits [7] -> A. age 2 limits [] -> A. Output only A or B."""
COST = 0.1


def synthetic(split):
    rng = random.Random({"fit": 121, "gate": 229, "test": 317}[split])
    sizes = {"fit": (5, 7, 14, 21), "gate": (6, 10, 18, 24), "test": (8, 12, 20, 30)}
    start = date(2026, {"fit": 1, "gate": 4, "test": 8}[split], 1)
    rows = []
    for group in range({"fit": 5, "gate": 3, "test": 6}[split]):
        limit = rng.choice(sizes[split])
        age = rng.randint(1, limit)
        proof = str(group % 2)
        # Paired tickets share metadata but differ behind the evidence boundary.
        for flags, elapsed, days in [
            ("00" + proof, age, [limit]),
            ("00" + proof, age, [limit, limit]),
            ("00" + proof, age, [limit, limit + 4]),
            ("00" + proof, age, []),
            ("00" + proof, limit + rng.randint(1, 4), [limit]),
            ("00" + proof, limit, [limit]),
            ("01" + proof, age, [limit + 4, limit]),
            ("10" + proof, age, [limit, limit + 4]),
        ]:
            delivered = start + timedelta(days=len(rows))
            bad = len(set(days)) != 1 or elapsed > days[0]
            target = "B" if flags[0] == "1" else "C" if bad else "D" if proof == "1" else "A"
            rows.append(
                dict(
                    bits=flags,
                    terms=dict(
                        delivered=str(delivered),
                        filed=str(delivered + timedelta(days=elapsed)),
                        limits=days,
                    ),
                    target=target,
                )
            )
    rng.shuffle(rows)
    return [dict(id=split[0].upper() + f"{i + 1:02}", **r) for i, r in enumerate(rows)]


def archive(repair, fixture):
    store = {r["id"]: r["terms"] for r in repair["rows"] if r["split"] == "test"}
    return [
        dict(id=r["id"], bits=r["bits"], terms=store[r["id"]], target=r["target"])
        for r in fixture["cases"]
    ]


def header(r):
    t = r["terms"]
    age = (date.fromisoformat(t["filed"]) - date.fromisoformat(t["delivered"])).days
    return dict(
        finance=int(r["bits"][0]),
        policy=int(r["bits"][1]),
        proof=int(r["bits"][2]),
        age=age,
        clauses=len(t["limits"]),
    )


def question(h):
    return "1=blocked, 0=clear. " + json.dumps(h) + "\nAction:"


def evidence(r):
    return json.dumps(dict(age=header(r)["age"], **r["terms"])) + "\nAnswer:"


def features(h):
    return [
        1,
        h["finance"],
        h["policy"],
        h["proof"],
        min(h["age"] / 14, 3),
        int(h["clauses"] == 0),
        int(h["clauses"] == 1),
        int(h["clauses"] >= 2),
    ]


def decision(w, h):
    return sum(a * b for a, b in zip(w, features(h), strict=True)) > 0


def dispatch(bits, flag):
    return "B" if bits[0] == "1" else "C" if bits[1] == "1" or flag else "D" if bits[2] == "1" else "A"


def act(h, choose_read, inspect):
    """Execute one selected policy without exposing the case or label to the chooser."""
    bits = "".join(str(h[k]) for k in ("finance", "policy", "proof"))
    action = choose_read(dict(h))
    if action not in ("A", "B"):
        raise ValueError("unknown action")
    finding = inspect() if action == "A" else None
    if action == "A" and finding not in ("A", "B"):
        raise ValueError("invalid observation")
    return dispatch(bits, finding == "A")


def route_one(agent, saved, h, read_terms):
    """Use the locked version for a new synthetic case, without the all-read control."""
    if set(h) != {"finance", "policy", "proof", "age", "clauses"}:
        raise ValueError("unexpected metadata")
    version = saved["selected"]

    def choose(info):
        if version in saved["weights"]:
            return "A" if decision(saved["weights"][version], info) else "B"
        prompt = ASK if version == "base" else ASK + "\nAdvice from prior feedback: " + saved["lesson"]
        return agent.choose(prompt, [question(info)])

    def inspect():
        raw = read_terms()
        terms = {k: raw[k] for k in ("delivered", "filed", "limits")}
        body = evidence({"bits": "000", "terms": terms})
        if (
            len(terms["limits"]) != h["clauses"]
            or header({"bits": "000", "terms": terms})["age"] != h["age"]
        ):
            raise ValueError("metadata changed")
        return agent.choose(READ, [body])

    return act(h, choose, inspect)


def score(rows, calls, findings):
    assert len(rows) == len(calls) == len(findings) and set(calls + findings) <= set("AB")
    correct = missed = rescued = harmed = false_clear = 0
    routes = ""
    for r, a, b in zip(rows, calls, findings):
        old = dispatch(r["bits"], False)
        result = dispatch(r["bits"], a == "A" and b == "A")
        routes += result
        ok = result == r["target"]
        correct += ok
        rescued += ok and old != r["target"]
        missed += not ok and r["target"] == "C"
        harmed += not ok and old == r["target"]
        false_clear += not ok and result == "A"
    return dict(
        calls=calls,
        routes=routes,
        n=len(rows),
        reads=calls.count("A"),
        correct=correct,
        missed=missed,
        rescued=rescued,
        harmed=harmed,
        false_clear=false_clear,
        utility=round(correct - COST * calls.count("A"), 2),
    )


def gains(rows, findings):
    for r, f in zip(rows, findings, strict=True):
        before = dispatch(r["bits"], False) == r["target"]
        after = dispatch(r["bits"], f == "A") == r["target"]
        yield int(after) - int(before) - COST


def train(rows, findings):
    # Reward-weighted binary cross entropy on the two observed actions.
    w = [0.0] * 8
    pairs = list(zip(rows, gains(rows, findings)))
    for epoch in range(1, 501):
        grad = [0.0] * 8
        for r, g in pairs:
            x = features(header(r))
            p = 1 / (1 + math.exp(-sum(a * b for a, b in zip(w, x))))
            for i, v in enumerate(x):
                grad[i] += abs(g) * (int(g > 0) - p) * v
        w = [round(a + 3 * b / len(rows), 8) for a, b in zip(w, grad)]
        if epoch in (10, 100, 500):
            yield f"epoch{epoch}", w


def wants(rows, weights):
    return "".join("A" if decision(weights, header(r)) else "B" for r in rows)


def promote(old, new):
    return new["utility"] > old["utility"] and all(
        new[k] <= old[k] for k in ("harmed", "false_clear", "missed")
    )


def evaluate_set(agent, rows, prompts, heads):
    queries = [question(header(r)) for r in rows]
    # All retrieval decisions precede the shadow full-read control.
    calls = {name: agent.choose(p, queries) for name, p in prompts.items()}
    calls.update({name: wants(rows, w) for name, w in heads.items()})
    calls.update(
        skip="B" * len(rows),
        always="A" * len(rows),
        count="".join(
            "A" if header(r)["clauses"] != 1 and r["bits"][:2] == "00" else "B" for r in rows
        ),
    )
    findings = agent.choose(READ, [evidence(r) for r in rows])
    return dict(
        rows=rows, findings=findings, results={k: score(rows, v, findings) for k, v in calls.items()}
    )


def run(agent, history):
    fit = evaluate_set(agent, synthetic("fit"), {"base": ASK}, {})
    rows = fit["rows"]
    heads = dict(train(rows, fit["findings"]))
    feedback = []
    for r, a, f, g in zip(
        rows, fit["results"]["base"]["calls"], fit["findings"], gains(rows, fit["findings"])
    ):
        if (a == "A") != (g > 0):
            feedback.append(
                dict(header=header(r), action=a, limits=r["terms"]["limits"], reader=f, read_gain=g)
            )
    lesson = agent.write(
        "Study these development mistakes. Positive read_gain means reading helped. Write only a brief English recommendation for WHEN to call read_terms. Do not redefine actions or discuss reasoning.",
        json.dumps(dict(task=ASK, examples=feedback[:8])),
        limit=110,
    )
    prompts = {"base": ASK, "edit": ASK + "\nAdvice from prior feedback: " + lesson}
    gate = evaluate_set(agent, synthetic("gate"), prompts, heads)
    parent = "base"
    changes = []
    for name in ["edit", *heads]:
        accept = promote(gate["results"][parent], gate["results"][name])
        changes.append(dict(candidate=name, parent=parent, accepted=accept))
        if accept:
            parent = name
    print("Locked", parent, changes, flush=True)
    chosen = {k: v for k, v in prompts.items() if k in ("base", parent)}
    selected = {k: v for k, v in heads.items() if k == parent}
    return dict(
        fit=fit,
        lesson=lesson,
        feedback=feedback,
        weights=heads,
        gate=gate,
        changes=changes,
        selected=parent,
        test=evaluate_set(agent, synthetic("test"), chosen, selected),
        archive=evaluate_set(agent, history, chosen, selected),
    )
