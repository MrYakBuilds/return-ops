"""Budget two distinct calendars per zone. Dropping a hot binding never deletes the archive."""

from collections import Counter
from datetime import date

from .conflict import START, N


def hot(record, method):
    aliases = record["alias"]
    versions = list(aliases)
    newest = aliases[versions[-1]]
    tail = list(dict.fromkeys(reversed(list(aliases.values()))))
    if method == "latest":
        return {newest}
    if method == "fifo":
        return set(tail[:2])
    counts = Counter(aliases.values())
    others = [i for i in tail if i != newest]
    if not others:
        return {newest}
    if method == "coverage":
        return {newest, max(others, key=counts.get)}
    if method == "exception":
        # Maximize the number of exceptions to current offsets served locally.
        def expand(i):
            seq = record["schedules"][i]
            return [
                v
                for j, (_, v) in enumerate(seq)
                for _ in range(seq[j][0], seq[j + 1][0] if j + 1 < len(seq) else N)
            ]

        current = expand(newest)

        def value(i):
            return counts[i] * sum(a != b for a, b in zip(expand(i), current, strict=True))

        return {newest, max(others, key=value)}
    raise ValueError("unknown budget policy")


def assess(index):
    output = {}
    for method in ("latest", "fifo", "coverage", "exception"):
        slots = hits = exceptions = protected = total = 0
        keep = {}
        for z, r in index.items():
            chosen = hot(r, method)
            keep[z] = sorted(chosen)
            slots += len(chosen)
            current = r["schedules"][list(r["alias"].values())[-1]]
            for code in r["alias"].values():
                seq = r["schedules"][code]
                total += N
                hits += N * (code in chosen)
                starts = sorted({a for a, b in current + seq} | {N})
                for a, b in zip(starts, starts[1:]):
                    old = next(y for x, y in reversed(seq) if x <= a)
                    new = next(y for x, y in reversed(current) if x <= a)
                    if old != new:
                        exceptions += b - a
                        protected += (b - a) * (code in chosen)
        output[method] = dict(
            slots=slots, hits=hits, total=total, exceptions=exceptions, protected=protected, keep=keep
        )
    return output


def recall(record, retained, release, day, reader):
    if not 0 <= (date.fromisoformat(day) - START.date()).days < N:
        raise LookupError("outside indexed horizon")
    slot = record["alias"][release]
    if slot not in retained:
        return reader(release, day)
    from .conflict import lookup

    return lookup(record, release, day)


def answer(index, zone, day, version, policy, online=True):
    """A noon-only example backed by the preverified, read-only release grid."""
    record = index[zone]
    trace = {"zone": zone, "requested": version, "day": day, "scope": "12:00 UTC", "reads": 0}
    chosen = hot(record, policy)

    def fetch(v, d):
        trace["reads"] += 1
        if not online:
            raise LookupError("archive unavailable")
        from .conflict import lookup

        return lookup(record, v, d)

    try:
        minutes = recall(record, chosen, version, day, fetch)
    except LookupError:
        return dict(trace, status="abstain")
    return dict(trace, status="archive" if trace["reads"] else "cache", offset_minutes=minutes)


if __name__ == "__main__":
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--query", nargs=3, metavar=("ZONE", "DAY", "RELEASE"))
    parser.add_argument(
        "--policy", choices=["latest", "fifo", "coverage", "exception"], default="exception"
    )
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    data = json.loads(Path("web/conflict.json").read_text(encoding="utf8"))["index"]
    if args.query:
        try:
            print(json.dumps(answer(data, *args.query, args.policy, not args.offline)))
        except (ValueError, KeyError):
            parser.error("unknown zone, date or edition")
    else:
        Path("retention.json").write_text(json.dumps(assess(data), indent=2) + "\n", encoding="utf8")
