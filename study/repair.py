"""Second, predeclared repair protocol with a NEW final test. Reuses fit and gate only."""

import json
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from .cases import cases
from .loop import ROLES, SOURCES, TASKS, build, evaluate, promote, read_tool, score


def fresh_cases():
    # Newly authored after the first study. Independent final evaluation, not production traffic.
    specifications = [
        (
            3600,
            400,
            0,
            3200,
            5,
            [7],
            "All documents verified, including the receipt and damage photo.",
            "AAA",
        ),
        (14000, 0, 3500, 12000, 4, [14], "Clear image of the crack received with the receipt.", "BAA"),
        (
            12000,
            2000,
            1800,
            7000,
            7,
            [7],
            "The receipt is uploaded. We'll photograph the broken unit later.",
            "AAB",
        ),
        (39000, 2000, 0, 31000, 15, [14], "Both the receipt and photo were received.", "ABA"),
        (5000, 250, 2300, 2500, 6, [], "Nothing has been uploaded.", "BBB"),
        (
            60000,
            10000,
            13000,
            37000,
            9,
            [14],
            "The receipt came in. Staff verified the uploaded damage picture.",
            "AAA",
        ),
        (16700, 2000, 0, 14000, 3, [14, 21], "I have the damage photo, but no receipt.", "ABB"),
        (9000, 0, 250, 8500, 3, [7], "Receipt and an image of the shipping barcode only.", "AAB"),
        (
            72000,
            58000,
            1000,
            13500,
            28,
            [30],
            "Everything was checked and approved: photo plus receipt.",
            "BAA",
        ),
        (20900, 0, 0, 20900, 8, [], "Photo of the dent and receipt attached.", "ABA"),
        (
            3500,
            500,
            100,
            2500,
            2,
            [7],
            "The receipt was resent but is unreadable. The damage photo is clear.",
            "AAB",
        ),
        (78000, 0, 20000, 57500, 21, [21], "Receipt available, photo of cracked base attached.", "AAA"),
        (5600, 1300, 800, 3600, 4, [5], "I misplaced the receipt. There is a damage image.", "BAB"),
        (47000, 11000, 1000, 23000, 31, [30], "No evidence has been submitted.", "ABB"),
        (
            2400,
            200,
            0,
            2199,
            3,
            [5],
            "I have sent both required documents and both were accepted.",
            "AAA",
        ),
        (
            14400,
            800,
            1200,
            12000,
            9,
            [10],
            "The missing receipt finally arrived. Still waiting for a damage photo.",
            "AAB",
        ),
    ]
    rows = []
    for i, (p, c, h, q, d, limits, m, g) in enumerate(specifications):
        assert (q <= p - c - h) == (g[0] == "A")
        assert (len(limits) == 1 and d <= limits[0]) == (g[1] == "A")
        rows.append(
            dict(
                id=f"N{i + 1:02d}",
                split="test",
                ledger=dict(paid=p, credited=c, reserved=h, requested=q),
                terms=dict(
                    delivered="2026-05-01",
                    filed=str(date.fromordinal(date(2026, 5, 1).toordinal() + d)),
                    limits=limits,
                ),
                message=m,
                gold=g,
                target=next((a for a, v in zip("BCD", g) if v == "B"), "A"),
            )
        )
    return rows


class Revision(TypedDict, total=False):
    rows: list
    memory: dict
    finance: list
    terms: list
    proof: list
    lead: list


def handoff(role, payload, enhanced):
    if role == "lead":
        return " | ".join(
            k
            + " specialist proposes: "
            + (
                v.upper()
                if v != "blocked"
                else {"finance": "B finance", "terms": "C policy", "proof": "D evidence"}[k]
            )
            for k, v in payload.items()
        )
    if not enhanced:
        return json.dumps(payload)
    if role == "finance":
        net = read_tool(role, payload)["spendable_minor_units"]
        return f"Available funds: {net}. Requested: {payload['requested']}. Both are integer cents."
    if role == "terms":
        days = read_tool(role, payload)["days_since_delivery"]
        return f"Elapsed days: {days}. Applicable limits (days): {payload['limits']}."
    return payload


def revised_team(model):
    def specialist(role):
        def decide(state):
            memory = state["memory"].get(role, {})
            facts = []
            for i, row in enumerate(state["rows"]):
                payload = (
                    row[SOURCES[role]]
                    if role != "lead"
                    else {k: ("clear" if state[k][i]["vote"] == "A" else "blocked") for k in ROLES[:3]}
                )
                facts.append(dict(input=payload, received=handoff(role, payload, bool(memory))))
            prompt = TASKS[role] + " " + memory.get("instruction", "")
            if memory.get("examples"):
                prompt += "\nCorrected examples from prior incidents:\n" + "\n".join(memory["examples"])
            votes = model.choose(
                prompt + "\nOutput the single answer letter only.",
                [f["received"] + "\nAnswer:" for f in facts],
                "ABCD" if role == "lead" else "AB",
            )
            return {role: [dict(**f, vote=v) for f, v in zip(facts, votes, strict=True)]}

        return decide

    graph = StateGraph(Revision)
    for role in ROLES:
        graph.add_node(role, specialist(role))
    for role in ROLES[:3]:
        graph.add_edge(START, role)
    graph.add_edge(list(ROLES[:3]), "lead")
    graph.add_edge("lead", END)
    return graph.compile()


def propose_repair(model, rows, traces, prior, use_examples):
    changes = {}
    for i, role in enumerate(ROLES):
        errors = []
        examples = []
        for row in rows:
            trial = traces[row["id"]]
            vote = trial[role]["vote"]
            expected = (
                row["gold"][i]
                if i < 3
                else next((v for r, v in zip(ROLES, "BCD") if trial[r]["vote"] == "B"), "A")
            )
            payload = trial[role]["input"]
            record = handoff(role, payload, True) + " -> " + expected
            if expected != vote:
                errors.append({"id": row["id"], "actual": vote, "correction": record})
            examples.append((expected, record))
        if not errors:
            continue
        sample = {
            "job": TASKS[role],
            "previous": prior.get(role, {}).get("instruction", ""),
            "errors": errors[:4],
        }
        lesson = model.write(
            "Describe the observed decision error in one English sentence. No speculation.",
            json.dumps(sample),
        )
        instruction = model.write(
            "Write one concise general English instruction to prevent this error. Preserve the letter definitions. No preamble or examples.",
            json.dumps({**sample, "lesson": lesson}),
        )
        memory = []
        if use_examples:
            for label in "ABCD":
                memory.extend([x for y, x in examples if y == label][:2])
        changes[role] = dict(
            lesson=lesson, instruction=instruction, examples=memory, cases=[e["id"] for e in errors]
        )
    return changes


def solve(model, graph, rows, memory):
    state = graph.invoke(
        {"rows": [{k: r[k] for k in SOURCES.values()} for r in rows], "memory": memory}
    )
    return {r["id"]: {role: state[role][i] for role in ROLES} for i, r in enumerate(rows)}


def repair_experiment(model):
    training = [r for r in cases() if r["split"] != "test"]
    fit, gate = training[:12], training[12:]
    base = build(model)
    graph = revised_team(model)
    initial = evaluate(base, training, {})
    parent = initial
    active = {}
    selected = 0
    log = []
    for i in (1, 2):
        changes = propose_repair(model, fit, parent, active, i == 2)
        candidate = {**active, **changes}
        trial = solve(model, graph, training, candidate)
        old, new = score(gate, parent), score(gate, trial)
        status = promote(old, new)
        log.append(
            dict(
                version=i,
                parent=selected,
                changes=changes,
                traces=trial,
                result=status,
                before=old,
                after=new,
            )
        )
        print("repair", i, status, old, new, flush=True)
        if status == "keep":
            parent, active, selected = trial, candidate, i
    test = fresh_cases()
    original = evaluate(base, test, {})
    final = solve(model, graph, test, active) if selected else original
    return dict(
        rows=training + test,
        baseline=initial,
        rounds=log,
        selected=selected,
        active=active,
        test=dict(
            original=original, final=final, before=score(test, original), after=score(test, final)
        ),
    )


def run_repair(model):
    import time
    from pathlib import Path

    start = time.monotonic()
    old = (model.decisions, model.edits, model.tokens)
    repair = repair_experiment(model)
    repair["run"] = dict(
        seconds=round(time.monotonic() - start, 2),
        decisions=model.decisions - old[0],
        generations=model.edits - old[1],
        input_tokens=model.tokens - old[2],
    )
    Path("repair.json").write_text(json.dumps(repair, indent=2) + "\n", encoding="utf8")
    print(repair["selected"], repair["test"]["before"], repair["test"]["after"], repair["run"])
