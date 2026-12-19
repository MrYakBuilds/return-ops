"""Predict a recorded binary fee flag using counts by pickup zone. Event dates, no rule dates."""

import json
from collections import defaultdict
from datetime import date, timedelta

SYSTEM = """Review two consecutive closed days of charge predictions. Gap is observed minus predicted in percentage points.
A = monitor when both absolute gaps are below 20. B = request a fresh model evaluation if BOTH gaps reach 20 in the same direction. C = wait for confirmation if only one gap is large or directions differ. Never decide a price.
Examples: [0.0,-1.2] A, [0.2,72.5] C, [-33,-42] B, [65,70] B. Output one letter."""


def merge(day_rows):
    counts = defaultdict(lambda: [0, 0])
    for rows in day_rows:
        for z, n, y in rows:
            if not 0 <= y <= n or n < 1:
                raise ValueError("bad counts")
            counts[z][0] += n
            counts[z][1] += y
    return [[z, *counts[z]] for z in sorted(counts)]


def fit(rows):
    n = sum(v for _, v, _ in rows)
    mean = sum(y for _, _, y in rows) / n
    return {"*": round(mean, 9), **{str(z): round((y + 20 * mean) / (v + 20), 9) for z, v, y in rows}}


def metrics(rows, model):
    n = y = right = 0
    pred = loss = 0.0
    for zone, count, charged in rows:
        p = model.get(str(zone), model["*"])
        n += count
        y += charged
        pred += count * p
        loss += charged * (1 - p) ** 2 + (count - charged) * p**2
        right += charged if p >= 0.5 else count - charged
    return dict(
        n=n,
        y=y,
        correct=right,
        rate=round(y / n, 7),
        forecast=round(pred / n, 7),
        brier=round(loss / n, 7),
        gap=round(100 * (y - pred) / n, 3),
    )


def trigger(gaps, threshold=20):
    a, b = gaps
    return min(abs(a), abs(b)) >= threshold and a * b > 0


def resolve(bank, event, known):
    eligible = [v for v in bank if v["effective"] <= event and v["known"] <= known]
    if not eligible:
        raise LookupError("no version available")
    return max(eligible, key=lambda v: (v["effective"], v["known"]))


def next_day(stamp):
    return (date.fromisoformat(stamp) + timedelta(days=1)).isoformat()


def load_stream(stream):
    dates = sorted(stream)
    if len(dates) < 40 or any(next_day(a) != b for a, b in zip(dates, dates[1:])):
        raise ValueError("insufficient or discontinuous stream")
    return dates


def run_stream(stream, agent):
    dates = load_stream(stream)
    seed = merge(stream[d] for d in dates[:2])
    original = fit(seed)
    bank = [dict(effective=dates[0], known=dates[2], model=original)]
    daily = []
    events = []
    pending = None
    trail = []
    recent = original
    for i, stamp in enumerate(dates):
        rows = stream[stamp]
        now = bank[-1]["model"]
        result = metrics(rows, now)
        phase = (
            "seed" if i < 2 else "archive" if i < 4 else "test" if i >= len(dates) - 28 else "online"
        )
        record = dict(day=stamp, phase=phase, version=len(bank) - 1, **result)
        daily.append(record)
        if phase != "online":
            continue
        trail.append((stamp, result["gap"]))
        if pending:
            proposal = pending.pop("model")
            shadow = metrics(rows, proposal)
            keep = result["brier"] - shadow["brier"] >= 0.002
            events.append(
                dict(
                    **pending,
                    validation=stamp,
                    live=result["brier"],
                    shadow=shadow["brier"],
                    accepted=keep,
                )
            )
            if keep:
                bank.append(dict(effective=pending["start"], known=next_day(stamp), model=proposal))
                recent = proposal
                trail.clear()
            pending = None
            continue
        if len(trail) < 2 or i >= len(dates) - 29:
            continue
        gaps = [x[1] for x in trail[-2:]]
        action = agent.choose(SYSTEM, [json.dumps(gaps) + "\nDecision:"])
        if action not in ("A", "B", "C"):
            raise ValueError("invalid inspection")
        guard = trigger(gaps)
        record.update(action=action, guard=guard)
        if guard or action == "B":
            proposal = fit(merge(stream[d] for d, _ in trail[-2:]))
            pending = dict(
                start=trail[-2][0], alert=stamp, gaps=gaps, action=action, guard=guard, model=proposal
            )
    restored = json.loads(json.dumps(bank))
    old_rows = merge(stream[d] for d in dates[2:4])
    new_rows = merge(stream[d] for d in dates[-28:])
    old_version = resolve(restored, dates[2], dates[-1])
    new_version = resolve(restored, dates[-28], dates[-1])
    checks = {}
    # Replay pools the two seed days and the latest accepted two-day training window.
    replay = original
    if len(bank) > 1:
        start = bank[-1]["effective"]
        replay = fit(merge([seed, stream[start], stream[next_day(start)]]))
    for name, then, now in [
        ("frozen", original, original),
        ("overwrite", recent, recent),
        ("replay", replay, replay),
        ("versioned", old_version["model"], new_version["model"]),
    ]:
        checks[name] = {"old": metrics(old_rows, then), "new": metrics(new_rows, now)}
    for event in events:
        if event["accepted"]:
            observation = {k: event[k] for k in ["gaps", "live", "shadow"]}
            event["note"] = agent.write(
                "Draft one brief English monitoring note under 45 words. Gaps are observed minus predicted in percentage points. Lower Brier loss is better. Compare live with shadow and recommend a reversible next step. Do not infer causes.",
                json.dumps(observation),
                limit=82,
            )
    return dict(daily=daily, events=events, bank=bank, checks=checks)


def run_all(data, agent):
    return dict(
        sources=data["sources"], streams={k: run_stream(v, agent) for k, v in data["streams"].items()}
    )
