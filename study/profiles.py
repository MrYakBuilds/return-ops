"""Delayed full-feedback expert routing, in weekly order. Standard library only."""

import json
from pathlib import Path
from random import Random
from statistics import mean

NAMES = ("fast", "slow", "tree")
BANDS = ("low", "medium", "high")


def pooled(week):
    groups = week["groups"]
    return dict(
        n=sum(g["n"] for g in groups), errors=[sum(g["errors"][i] for g in groups) for i in range(3)]
    )


def scores(group):
    # Remove the common difficulty of the week before checking relative deterioration.
    losses = group["errors"]
    scale = mean(losses) or 1
    return [(v - min(losses)) / scale for v in losses]


def average(rows):
    return [mean(col) for col in zip(*rows, strict=True)]


def best(values):
    return min(range(3), key=values.__getitem__)


def profile(history, incumbent, threshold=0.08):
    old = average(history[-8:-3])
    recent = average(history[-3:])
    lead = best(recent)
    alerts = [
        recent[i] - old[i] > threshold and sum(w[i] > old[i] + threshold for w in history[-3:]) >= 2
        for i in range(3)
    ]
    gain = recent[incumbent] - recent[lead]
    switch = lead != incumbent and (alerts[incumbent] or gain > threshold) and gain > 0.01
    return dict(
        old=old, recent=recent, alerts=alerts, previous=incumbent, choice=lead if switch else incumbent
    )


def replay(weeks, delay=1, threshold=0.08):
    if not 1 <= delay <= 4:
        raise ValueError("delay")
    records = []
    incumbent = []
    frozen = []
    for t in range(8, len(weeks)):
        past = weeks[: t - delay + 1]
        global_pick = best(average([scores(pooled(w)) for w in past[-3:]]))
        for b in range(3):
            h = [scores(w["groups"][b]) for w in past]
            if t == 8:
                frozen.append(best(average(h)))
                incumbent.append(frozen[b])
            p = profile(h, incumbent[b], threshold)
            incumbent[b] = p["choice"]
            records.append(
                dict(
                    t=t,
                    band=b,
                    cut=len(h) - 1,
                    fixed=frozen[b],
                    lifetime=best(average(h)),
                    global_pick=global_pick,
                    rolling=best(p["recent"]),
                    **p,
                )
            )
    return records


def compare(weeks, recs):
    total = sum(weeks[r["t"]]["groups"][r["band"]]["n"] for r in recs)
    results = {}
    for key in [
        *NAMES,
        "blend",
        "fixed",
        "lifetime",
        "global_pick",
        "rolling",
        "choice",
        "oracle",
        "llm",
        "reverse",
    ]:
        if key in ("llm", "reverse") and key not in recs[0]:
            continue
        loss = 0
        for r in recs:
            g = weeks[r["t"]]["groups"][r["band"]]
            err = g["errors"]
            if key == "blend":
                loss += g["blend"]
            elif key == "oracle":
                loss += min(err)
            else:
                idx = NAMES.index(key) if key in NAMES else r[key]
                loss += err[idx]
        results[key] = round(loss / total, 6)
    return results


def savings(weeks, records):
    """Four-week moving blocks. Keep the policy path fixed and resample paired errors."""
    stats = []
    for t in range(8, len(weeks)):
        diff = n = 0
        for r in records:
            if r["t"] == t:
                g = weeks[t]["groups"][r["band"]]
                diff += g["errors"][r["fixed"]] - g["errors"][r["choice"]]
                n += g["n"]
        stats.append((diff, n))
    rng = Random(25)
    draws = []
    for _ in range(4000):
        block = [
            stats[(start + j) % len(stats)]
            for start in rng.choices(range(len(stats)), k=len(stats) // 4)
            for j in range(4)
        ]
        draws.append(sum(x for x, _ in block) / sum(n for _, n in block))
    draws.sort()
    return round(draws[99], 6), round(draws[3899], 6)


def report(d):
    weeks = d["weeks"]
    print("savings interval", savings(weeks, replay(weeks)))
    for lag in (1, 2, 4):
        recs = replay(weeks, lag)
        if lag == 1 and "votes" in d:
            for r, v in zip(recs, d["votes"], strict=True):
                r.update(llm=v[0], reverse=v[1])
            print("order changes", sum(r["llm"] != r["reverse"] for r in recs))
        switches = [r for r in recs if r["choice"] != r["previous"]]
        print(
            "delay",
            lag,
            compare(weeks, recs),
            "switches",
            len(switches),
            "alert switches",
            sum(r["alerts"][r["previous"]] for r in switches),
        )
        if lag == 1:
            for b in range(3):
                group = [r for r in recs if r["band"] == b]
                print(
                    BANDS[b],
                    compare(weeks, group),
                    "allocation",
                    [sum(r["choice"] == i for r in group) for i in range(3)],
                )
    for threshold in (0, 0.04, 0.08, 0.16):
        recs = replay(weeks, threshold=threshold)
        print(
            threshold, compare(weeks, recs)["choice"], sum(r["choice"] != r["previous"] for r in recs)
        )


if __name__ == "__main__":
    report(json.loads((Path(__file__).resolve().parents[1] / "web/profiles.json").read_text()))
