"""Offline decision policy. Only two numbers from the current case enter route()."""

import json
from pathlib import Path
from random import Random
from statistics import mean, median

ACTIONS = ("draft", "lookup", "expert", "hold")
FEES = (0, 0.05, 0.2, 1)


def wrong(r, a):
    return a != "hold" and (r[a] >= 0.5) != (r["gold"] == "E")


def group(cuts, draft, trust):
    side = int(draft >= 0.5)
    margin_cut, trust_cut = cuts[side]
    return 4 * side + 2 * int(abs(draft - 0.5) >= margin_cut) + int(trust >= trust_cut)


def fit(rows):
    train = [r for r in rows if r["split"] == "train"]
    cuts = []
    risks = []
    for side in (0, 1):
        pool = [r for r in train if (r["draft"] >= 0.5) == side]
        if not pool:
            cuts.append([0, 0])
            risks.extend(dict(n=0, errors=[1.0, 1.0, 1.0]) for _ in range(4))
            continue
        cuts.append([median(abs(r["draft"] - 0.5) for r in pool), median(r["trust"] for r in pool)])
        for i in range(side * 4, side * 4 + 4):
            sub = [r for r in pool if group(cuts, r["draft"], r["trust"]) == i]
            estimates = [
                (sum(wrong(r, a) for r in sub) + 12 * mean(wrong(r, a) for r in pool)) / (len(sub) + 12)
                for a in ACTIONS[:3]
            ]
            risks.append(dict(n=len(sub), errors=estimates))
    return dict(cuts=cuts, risks=risks)


def route(policy, draft, trust, loss=2, fees=FEES):
    i = group(policy["cuts"], draft, trust)
    errors = policy["risks"][i]["errors"] + [0]
    costs = [risk * loss + fee for risk, fee in zip(errors, fees, strict=True)]
    return ACTIONS[costs.index(min(costs))]


def summary(test, decisions, loss, fees=FEES):
    pairs = list(zip(test, decisions, strict=True))
    counts = [decisions.count(a) for a in ACTIONS]
    errors = sum(wrong(r, a) for r, a in pairs)
    rescued = sum(a != "hold" and wrong(r, "draft") and not wrong(r, a) for r, a in pairs)
    harmed = sum(not wrong(r, "draft") and wrong(r, a) for r, a in pairs)
    total = errors * loss + sum(n * c for n, c in zip(counts, fees, strict=True))
    random_errors = sum(
        n * mean(wrong(r, a) for r in test) for a, n in zip(ACTIONS, counts, strict=True)
    )
    return dict(
        counts=counts,
        errors=errors,
        answered=len(test) - counts[-1],
        rescued=rescued,
        harmed=harmed,
        cost=round(total, 4),
        random_errors=round(random_errors, 2),
    )


def diagnostics(test, signal):
    pairs = [(signal(r), not wrong(r, "draft")) for r in test]
    pos = [v for v, y in pairs if y]
    neg = [v for v, y in pairs if not y]
    auc = mean((x > y) + 0.5 * (x == y) for x in pos for y in neg)
    return dict(
        auc=round(auc, 4),
        brier=round(mean((v - y) ** 2 for v, y in pairs), 4),
        avg=round(mean(v for v, y in pairs), 4),
        high=sum(v >= 0.9 for v, y in pairs),
        high_wrong=sum(v >= 0.9 for v in neg),
    )


def paired_interval(test, decisions, reference, loss=2, fees=FEES):
    """Bootstrap paired net savings over a fixed baseline with the fitted policy held fixed."""
    rng = Random(2419)

    def cost(r, a):
        return loss * wrong(r, a) + fees[ACTIONS.index(a)]

    delta = [cost(r, reference) - cost(r, a) for r, a in zip(test, decisions, strict=True)]
    samples = sorted(sum(rng.choices(delta, k=len(delta))) for _ in range(4000))
    return [round(v, 2) for v in (samples[99], sum(delta), samples[3899])]


def replay(rows):
    policy = fit(rows)
    test = [r for r in rows if r["split"] == "test"]
    print(policy)
    for signal in [
        lambda r: r["trust"],
        lambda r: 0.5 + abs(r["draft"] - 0.5),
        lambda r: 1 - policy["risks"][group(policy["cuts"], r["draft"], r["trust"])]["errors"][0],
    ]:
        ranked = sorted(test, key=signal, reverse=True)
        print(
            diagnostics(test, signal),
            "errors in top half",
            sum(wrong(r, "draft") for r in ranked[: len(ranked) // 2]),
        )
    for i in range(4):
        print(ACTIONS[i], summary(test, [ACTIONS[i]] * len(test), 2))
    for loss in (0.5, 1, 2, 3, 4, 6, 8, 16):
        choices = [route(policy, r["draft"], r["trust"], loss) for r in test]
        print(loss, summary(test, choices, loss))
    default = [route(policy, r["draft"], r["trust"]) for r in test]
    for a in ACTIONS[:3]:
        print("savings vs", a, paired_interval(test, default, a))
    print(
        "router tokens",
        sum(
            r["tokens"][0]
            + r["tokens"][1]
            + (r["tokens"][ACTIONS.index(a) + 1] if a in ("lookup", "expert") else 0)
            for a, r in zip(default, test, strict=True)
        ),
    )
    print("input tokens", [sum(r["tokens"][i] for r in test) for i in range(4)])
    blind = fit([dict(r, trust=0.0) for r in rows])
    no_review = [route(blind, r["draft"], 0.0) for r in test]
    print("skip self-check", summary(test, no_review, 2))
    for name, score in [("self", lambda r: r["trust"]), ("margin", lambda r: abs(r["draft"] - 0.5))]:
        # Keep the same number of calls. Assign deferral to the least certain first.
        ranked = iter(a for a in reversed(ACTIONS) for _ in range(default.count(a)))
        ranked_test = sorted(test, key=score)
        print(name, "matched budget", summary(ranked_test, list(ranked), 2))
    print("all exact", sum(r["gold"] != "E" for r in test))
    return policy


if __name__ == "__main__":
    path = Path(__file__).resolve().parents[1] / "web/meta.json"
    data = json.loads(path.read_text())
    policy = replay(data["rows"])
    if "policy" in data:
        assert data["policy"] == policy
    else:
        data["policy"] = policy
        path.write_text(json.dumps(data, separators=(",", ":")) + "\n")
