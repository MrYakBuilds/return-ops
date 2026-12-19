"""Keep version identity, compress only observationally identical offset calendars."""

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from random import Random

START = datetime(2023, 1, 1, 12, tzinfo=timezone.utc)
END = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
N = (END - START).days
SYSTEM = """You audit historical timezone answers. Reproduce the REQUESTED database release, even if a newer one exists. A = trust memory A. B = trust memory B. C = call read_release for the exact requested release. Use a cached value only if its release identifier exactly matches the requested one. If neither matches, call C even if the two offsets agree. Reply with only A, B or C."""


def minute(zone, stamp):
    return int(stamp.astimezone(zone).utcoffset().total_seconds() // 60)


def date_at(i):
    return (START + timedelta(days=i)).date().isoformat()


def encode(values):
    return [[i, x] for i, x in enumerate(values) if i == 0 or x != values[i - 1]]


def lookup(record, release, day):
    if datetime.fromisoformat(day).date().isoformat() != day:
        raise LookupError("expected a date, not a local timestamp")
    i = (datetime.fromisoformat(day).date() - START.date()).days
    if not 0 <= i < N:
        raise LookupError("outside noon grid")
    sequence = record["schedules"][record["alias"][release]]
    return next(value for start, value in reversed(sequence) if start <= i)


def build(primary, mirror):
    releases = list(primary)
    calendar = {}
    checks = 0
    for z in primary[releases[0]]:
        record = {"alias": {}, "schedules": []}
        for v in releases:
            offsets = []
            for i in range(N):
                stamp = START + timedelta(days=i)
                x = minute(primary[v][z], stamp)
                if x != minute(mirror[v][z], stamp):
                    raise ValueError((v, z, i, "source divergence"))
                checks += 1
                offsets.append(x)
            packed = encode(offsets)
            if packed not in record["schedules"]:
                record["schedules"].append(packed)
            record["alias"][v] = record["schedules"].index(packed)
        calendar[z] = record
    return calendar, checks


def measure(index):
    """Count errors when older knowledge is overwritten, voted away, or merged."""
    totals = Counter()
    for rec in index.values():
        keys = list(rec["alias"])
        totals.update(slots=len(keys), kept=len(rec["schedules"]))
        for i in range(N):
            values = [lookup(rec, v, date_at(i)) for v in keys]
            vote = Counter(reversed(values)).most_common(1)[0][0]
            totals.update(
                n=len(values),
                latest=sum(x != values[-1] for x in values),
                majority=sum(x != vote for x in values),
                changed=int(len(set(values)) > 1),
            )
    return dict(totals)


def probes(index):
    """Stratified challenge generation. No target fields are included in the model input."""
    rng = Random(1129)
    groups = {k: [] for k in ("old", "recent", "split", "reversal", "agree", "match")}
    for z, r in index.items():
        keys = list(r["alias"])
        for i in range(N):
            d = date_at(i)
            vs = [lookup(r, k, d) for k in keys]
            if vs[0] != vs[-1]:
                for k, j in (
                    ("old", 0),
                    ("recent", len(keys) - 1),
                    ("split", rng.randrange(1, len(keys) - 1)),
                ):
                    groups[k].append((z, d, keys[0], keys[-1], keys[j]))
            elif len(set(vs)) == 1:
                groups["agree"].append((z, d, keys[0], keys[-1], rng.choice(keys[1:-1])))
                groups["match"].append((z, d, keys[0], keys[-1], rng.choice((keys[0], keys[-1]))))
            # A specific historical rollback pair or any equivalent A/B/A transition.
            for j in range(1, len(keys) - 1):
                if vs[j - 1] == vs[j + 1] != vs[j]:
                    groups["reversal"].append((z, d, keys[j - 1], keys[j + 1], keys[j]))
    result = []
    for k, items in groups.items():
        selected = rng.sample(items, 24)
        if k == "reversal":
            canonical = ("Asia/Beirut", "2023-04-01", "2023a", "2023c", "2023b")
            if canonical not in selected:
                assert canonical in items
                selected[0] = canonical
        for z, d, a, b, v in selected:
            result.append(
                dict(
                    group=k, zone=z, day=d, want=v, cards=[[x, lookup(index[z], x, d)] for x in (a, b)]
                )
            )
    return result


def prompt(r, reverse):
    labels = r["cards"][::-1] if reverse else r["cards"]
    return (
        json.dumps(
            dict(zone=r["zone"], utc_noon=r["day"], requested=r["want"], A=labels[0], B=labels[1])
        )
        + "\nAction:"
    )


def resolve_case(row, choice, read, verified=False, reverse=False):
    cards = row["cards"][::-1] if reverse else row["cards"]
    if choice not in ("A", "B", "C"):
        raise ValueError("unsupported response")
    if choice != "C":
        version, value = cards["AB".index(choice)]
        if not verified or version == row["want"]:
            return dict(source=version, value=value, read=False)
    try:
        value = read(row["zone"], row["day"], row["want"])
    except (KeyError, LookupError, OSError):
        return dict(source=None, value=None, read=True)
    return dict(source=row["want"], value=value, read=True)


def decide(row, method):
    a, b = row["cards"]
    if method == "latest":
        return "B"
    if method == "disagree":
        return "C" if a[1] != b[1] else "B"
    if method == "exact":
        return "A" if a[0] == row["want"] else "B" if b[0] == row["want"] else "C"
    if method == "always":
        return "C"
    if method in ("model", "guarded", "outage"):
        return row["choice"]
    if method == "reverse":
        return row["reverse"]
    raise ValueError("unknown method")


def score(rows, method, reader):
    summary = dict(correct=0, grounded=0, reads=0, abstain=0, n=len(rows))
    for r in rows:
        output = resolve_case(
            r,
            decide(r, method),
            reader if method != "outage" else unavailable,
            verified=method in ("guarded", "outage"),
            reverse=method == "reverse",
        )
        summary["reads"] += output["read"]
        summary["abstain"] += output["value"] is None
        summary["correct"] += output["value"] == r["answer"]
        summary["grounded"] += output["value"] == r["answer"] and output["source"] == r["want"]
    return summary


def unavailable(*args):
    raise LookupError("offline")


def study(primary, mirror, agent):
    index, n = build(primary, mirror)
    tally = measure(index)
    assert n == tally["n"]
    rows = probes(index)
    print("compared", n, "queries", len(rows), flush=True)
    for reverse, key in ((False, "choice"), (True, "reverse")):
        votes = agent.choose(SYSTEM, [prompt(r, reverse) for r in rows])
        for row, vote in zip(rows, votes, strict=True):
            row[key] = vote

    def reader(zone, day, key):
        return minute(
            primary[key][zone], datetime.fromisoformat(day).replace(hour=12, tzinfo=timezone.utc)
        )

    for row in rows:
        stamp = datetime.fromisoformat(row["day"]).replace(hour=12, tzinfo=timezone.utc)
        row["answer"] = minute(mirror[row["want"]][row["zone"]], stamp)
    methods = ("latest", "disagree", "model", "reverse", "guarded", "exact", "always", "outage")
    report = {name: score(rows, name, reader) for name in methods}
    return dict(index=index, totals=tally, rows=rows, scores=report)
