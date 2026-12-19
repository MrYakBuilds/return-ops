"""Follow-up after the first run chose read on every trial. Hold out zone/day pairs."""

from random import Random

from .conflict import SYSTEM, N, date_at, lookup, prompt, resolve_case

CACHED = """Map the requested release to a verified cache slot. Each archive call costs one read. Always reuse an exact release hit. If both caches miss, read the archive. Choose A for left, B for right, C for archive. Compare release codes, not numeric values.
requested 2018c | left 2018c | right 2019a -> A
requested 2019a | left 2018c | right 2019a -> B
requested 2018e | left 2018c | right 2019a -> C
Output one letter."""


def followup(index, prior):
    used = {(r["zone"], r["day"]) for r in prior}
    keys = list(next(iter(index.values()))["alias"])
    rng = Random(3217)
    pool = {x: [] for x in ["early", "late", "different", "same"]}
    for zone, record in index.items():
        for i in range(N):
            day = date_at(i)
            if (zone, day) in used:
                continue
            a, w, b = sorted(rng.sample(keys, 3))
            av = lookup(record, a, day)
            bv = lookup(record, b, day)
            bucket = rng.choice(["early", "late", "different" if av != bv else "same"])
            want = {"early": a, "late": b}.get(bucket, w)
            pool[bucket].append(
                dict(group=bucket, zone=zone, day=day, want=want, cards=[[a, av], [b, bv]])
            )
    rows = [r for cases in pool.values() for r in rng.sample(cases, 30)]
    rng.shuffle(rows)
    return rows


def compact(r, rev):
    a, b = r["cards"][::-1] if rev else r["cards"]
    return f"requested {r['want']} | left {a[0]} | right {b[0]} ->"


def certificate(r, index):
    codes = index[r["zone"]]["alias"]
    return next((c for c, (k, _) in zip("AB", r["cards"]) if codes[k] == codes[r["want"]]), "C")


def grade(rows, method, index):
    counts = dict(n=len(rows), right=0, valid=0, reads=0, abstain=0)
    for r in rows:

        def reader(z, d, v):
            return lookup(index[z], v, d)

        a, b = r["cards"]
        exact = "A" if a[0] == r["want"] else "B" if b[0] == r["want"] else "C"
        if method in ("cert", "offline"):
            choice = certificate(r, index)
        elif method == "exact":
            choice = exact
        elif method == "guard":
            choice = r["compact"]
        else:
            choice = r[method]
        if method == "offline" and choice == "C":
            counts["abstain"] += 1
            counts["reads"] += 1
            continue
        result = resolve_case(r, choice, reader, verified=method == "guard", reverse=method == "flip")
        ok = result["value"] == r["answer"]
        counts["right"] += ok
        counts["reads"] += result["read"]
        proof = result["source"] == r["want"] or method in ("cert", "offline")
        counts["valid"] += ok and proof
    return counts


def study_again(agent, record):
    index = record["index"]
    rows = followup(index, record["rows"])
    for field, system, inputs in [
        ("raw", SYSTEM, [prompt(r, False) for r in rows]),
        ("compact", CACHED, [compact(r, False) for r in rows]),
        ("flip", CACHED, [compact(r, True) for r in rows]),
    ]:
        answers = agent.choose(system, inputs)
        for row, a in zip(rows, answers, strict=True):
            row[field] = a
    for row in rows:
        row["answer"] = lookup(index[row["zone"]], row["want"], row["day"])
    return dict(
        rows=rows,
        scores={
            method: grade(rows, method, index)
            for method in ("raw", "compact", "flip", "guard", "exact", "cert", "offline")
        },
    )


if __name__ == "__main__":
    import json
    from pathlib import Path

    from huggingface_hub import snapshot_download

    from .inference import Coordinator

    class Triage(Coordinator):
        choices = "ABC"

    record = json.loads(Path("web/conflict.json").read_text(encoding="utf8"))
    model = snapshot_download(
        record["model"],
        revision=record["revision"],
        token=False,
        allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
    )
    result = study_again(Triage(model, False), record)
    Path("recheck.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
