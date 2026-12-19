"""Second study after observing the 48-ticket failure. The new split is evaluated once."""

import json
import random
from datetime import date, timedelta

from .inquiry import ASK, READ, evidence, header, promote, question, score, train, wants


def fresh():
    rng = random.Random(18357)
    rows = []
    for i in range(96):
        age = rng.randint(1, 36)
        limit = rng.choice([9, 13, 17, 25, 31])
        days = rng.choice(
            [
                [limit],
                [limit],
                [limit],
                [limit, limit],
                [],
                [limit, limit + 5],
                [limit] * 3,
                [limit, limit, limit + 5],
            ]
        )
        rng.shuffle(days)
        delivered = date(2027, 1, 1) + timedelta(days=i)
        blocked = not days or any(d != limit for d in days) or age > limit
        finance = rng.random() < 0.16
        policy = blocked and rng.random() < 0.45
        proof = rng.random() < 0.5
        bits = "".join(str(int(f)) for f in [finance, policy, proof])
        target = "B" if finance else "C" if blocked else "D" if proof else "A"
        rows.append(
            dict(
                id=f"X{i + 1:02}",
                bits=bits,
                target=target,
                terms=dict(
                    delivered=str(delivered), filed=str(delivered + timedelta(days=age)), limits=days
                ),
            )
        )
    return rows


def verify(r):
    limits = r["terms"]["limits"]
    return "B" if len(set(limits)) == 1 and header(r)["age"] <= limits[0] else "A"


def checked(rows):
    return "".join(map(verify, rows))


def lock(fit, gate):
    # Train only from the actual first-run Qwen observations and their scored outcomes.
    weights = dict(train(fit["rows"], fit["findings"]))
    rows = gate["rows"]
    raw = gate["findings"]
    # Joint selection of a query policy and a reader. No new holdout available here.
    parent = "all_model"
    trials = {parent: score(rows, "A" * len(rows), raw)}
    changes = []
    for reader, obs in [("model", raw), ("checked", checked(rows))]:
        for name, w in weights.items():
            key = name + "_" + reader
            trials[key] = score(rows, wants(rows, w), obs)
            ok = promote(trials[parent], trials[key])
            changes.append(dict(parent=parent, candidate=key, accepted=ok))
            if ok:
                parent = key
    return dict(selected=parent, gate=trials, changes=changes, weights=weights)


def compare(plan, rows, outputs):
    name, reader = plan["selected"].split("_")
    mask = wants(rows, plan["weights"][name]) if name != "all" else "A" * len(rows)
    # A stronger control reads whenever a policy objection can affect the queue.
    relevant = "".join("A" if r["bits"][:2] == "00" else "B" for r in rows)
    count = "".join(
        "A" if a == "A" and header(r)["clauses"] != 1 else "B" for a, r in zip(relevant, rows)
    )
    valid = checked(rows)
    trials = {
        "skip": score(rows, "B" * len(rows), outputs),
        "always": score(rows, "A" * len(rows), outputs),
        "relevant": score(rows, relevant, outputs),
        "count": score(rows, count, outputs),
        "learned": score(rows, mask, outputs),
        "selected": score(rows, mask, valid if reader == "checked" else outputs),
        "rule": score(rows, relevant, valid),
    }
    return dict(rows=rows, findings=outputs, verified=valid, results=trials)


def followup(agent, previous):
    plan = lock(previous["fit"], previous["gate"])
    print("Frozen follow-up", plan["selected"], flush=True)
    rows = fresh()
    queries = [question(header(r)) for r in rows]
    before = agent.choose(ASK, queries)
    revised = agent.choose(ASK + "\nAdvice from prior feedback: " + previous["lesson"], queries)
    observations = agent.choose(READ, [evidence(r) for r in rows])
    test = compare(plan, rows, observations)
    test["results"].update(
        base=score(rows, before, observations), edit=score(rows, revised, observations)
    )
    return dict(plan=plan, test=test)


if __name__ == "__main__":
    from pathlib import Path

    from huggingface_hub import snapshot_download

    from .inference import Coordinator

    class Verifier(Coordinator):
        choices = "AB"

    previous = json.loads(Path("web/inquiry.json").read_text(encoding="utf8"))
    path = snapshot_download(
        previous["model"],
        revision=previous["revision"],
        token=False,
        allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
    )
    result = followup(Verifier(path, True), previous)
    Path("transfer.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
