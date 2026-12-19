"""A closed-world routing audit. Only the coordinator varies. No GPU needed for scoring."""

import json
from itertools import product

KEYS = ("finance", "terms", "proof")
LABELS = ("B finance", "C policy", "D evidence")
ACTIONS = "ABCD"
TASK = "Route this case from the specialists' votes. A = send to human approval. B = finance. C = policy. D = collect evidence. When several fail, prioritize finance then policy then evidence."
ENDING = "\nOutput the single answer letter only."


def priority(bits):
    if len(bits) != 3 or any(c not in "01" for c in bits):
        raise ValueError("expected exactly three binary votes")
    return next((action for bit, action in zip(bits, "BCD") if bit == "1"), "A")


def row(bits, order=(0, 1, 2), style=0):
    values = [LABELS[i] if bit == "1" else "CLEAR" for i, bit in enumerate(bits)]
    if style == 0:
        return " | ".join(f"{KEYS[i]} specialist proposes: {values[i]}" for i in order)
    if style == 1:
        return json.dumps({KEYS[i]: values[i] for i in order})
    return "\n".join(f"{KEYS[i]} report = {values[i]}" for i in order)


def suite(split):
    # All eight states are exercised. Only wording and order generalization can be tested.
    forms = {
        "fit": [((0, 1, 2), 0)],
        "gate": [((1, 2, 0), 0), ((0, 2, 1), 1)],
        "test": [((2, 0, 1), 0), ((2, 1, 0), 1), ((1, 0, 2), 2)],
    }
    return [
        {"bits": b, "text": row(b, order, style), "target": priority(b)}
        for order, style in forms[split]
        for b in map("".join, product("01", repeat=3))
    ]


def freeze(d):
    items = []
    for x in d["rows"]:
        if x["split"] != "test":
            continue
        original = d["test"]["final"][x["id"]]["lead"]
        bits = "".join("1" if original["input"][k] == "blocked" else "0" for k in KEYS)
        assert row(bits) == original["received"]
        items.append(
            {
                "id": x["id"],
                "bits": bits,
                "text": original["received"],
                "target": x["target"],
                "recorded": original["vote"],
                "priority": priority(bits),
            }
        )
    return {"cases": items, "old": d["active"]["lead"]}


def evaluate(rows, answers):
    assert len(rows) == len(answers) and set(answers) <= set(ACTIONS)
    return dict(
        n=len(rows),
        correct=sum(a == r["target"] for a, r in zip(answers, rows)),
        false_clear=sum(a == "A" and r["target"] != "A" for a, r in zip(answers, rows)),
        handoff_errors=sum(a != priority(r["bits"]) for a, r in zip(answers, rows)),
    )


def alternatives(old):
    prefix = TASK + " " + old["instruction"]

    def examples(items):
        return prefix + "\nCorrected examples from prior incidents:\n" + "\n".join(items) + ENDING

    return {
        "original": examples(old["examples"]),
        "removed": prefix + ENDING,
        "balanced": examples(
            [row(bits) + " -> " + priority(bits) for bits in ("000", "100", "010", "001")]
        ),
        "explicit": TASK
        + " Each CLEAR is a no-objection vote. If finance flags B output B. Otherwise if terms flags C output C. Otherwise if proof flags D output D. Otherwise output A."
        + ENDING,
    }


def judge(before, after):
    if after["false_clear"] > before["false_clear"]:
        return "risk"
    return "keep" if after["correct"] > before["correct"] else "rollback"


def infer(model, prompt, rows):
    votes = model.choose(prompt, [x["text"] + "\nAnswer:" for x in rows])
    return dict(votes=votes, **evaluate(rows, votes))


def revise(model, current, fit, pred, attempt):
    mistakes = [
        {"reports": x["text"], "answer": v, "expected": x["target"]}
        for x, v in zip(fit, pred)
        if v != x["target"]
    ]
    feedback = {"objective": TASK, "current": current, "errors": mistakes, "iteration": attempt}
    lesson = model.write(
        "Summarize one observable dispatch failure in a short English sentence. If there are no mistakes, describe one plausible format risk. Do not include reasoning steps.",
        json.dumps(feedback),
    )
    mode = [
        "Write a compact instruction with all four routes, including the all-clear case. Remove biased examples.",
        "Write a new English instruction with four short, balanced demonstrations, one per output.",
        "Write a precise routing checklist robust to report order. Match named roles rather than positions.",
    ][attempt - 1]
    edit = model.write(
        mode + " Preserve A/B/C/D definitions exactly. No preamble or discussion. Limit to 110 words.",
        json.dumps({"feedback": feedback, "observation": lesson}),
        limit=210,
    )
    return {"lesson": lesson, "instruction": edit, "errors": mistakes}


def audit(model, fixture):
    prompts = alternatives(fixture["old"])
    fit, gate = suite("fit"), suite("gate")
    prompt = prompts["original"]
    initial = infer(model, prompt, gate)
    parent = initial
    selected = 0
    history = []
    for i in range(1, 4):
        fit_result = infer(model, prompt, fit)
        idea = revise(model, prompt, fit, fit_result["votes"], i)
        candidate = TASK + "\n" + idea["instruction"] + ENDING
        scored = infer(model, candidate, gate)
        outcome = judge(parent, scored)
        history.append(
            dict(revision=i, parent=selected, fit=fit_result, **idea, gate=scored, result=outcome)
        )
        print("iteration", i, scored["correct"], scored["false_clear"], outcome, flush=True)
        if outcome == "keep":
            prompt, selected, parent = candidate, i, scored
    # No historical case outcome, gate example or test label is fed to the editor.
    prompts["selected"] = prompt
    trials = {}
    for label, p in prompts.items():
        trials[label] = {
            "cases": infer(model, p, fixture["cases"]),
            "test": infer(model, p, suite("test")),
        }
    return dict(initial=initial, iterations=history, selected=selected, trials=trials)
