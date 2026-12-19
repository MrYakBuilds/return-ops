"""A model-only routing study. No access to payments, operator accounts or production stores."""

import json
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

ROLES = ("finance", "terms", "proof", "lead")
TASKS = {
    "finance": "Review the refund request against the order ledger. A = amount fits. B = amount exceeds funds.",
    "terms": "Review the dates and available policy limits in days. A = in policy. B = needs policy review.",
    "proof": "Check the message for both a receipt and a photo showing damage. A = complete. B = incomplete.",
    "lead": "Route this case from the specialists' votes. A = send to human approval. B = finance. C = policy. D = collect evidence. When several fail, prioritize finance then policy then evidence.",
}
SOURCES = {"finance": "ledger", "terms": "terms", "proof": "message"}
TOOLS = {"finance": "net_balance", "terms": "calendar", "proof": "checklist", "lead": "priority_card"}
INVARIANT = "Return one capital letter only. Never issue payments."


def read_tool(role, payload):
    if role == "finance":
        return {"spendable_minor_units": payload["paid"] - payload["credited"] - payload["reserved"]}
    if role == "terms":
        return {
            "days_since_delivery": (
                date.fromisoformat(payload["filed"]) - date.fromisoformat(payload["delivered"])
            ).days
        }
    if role == "proof":
        return "Two separate items must be present now: proof of payment and an image of the damage."
    return "Priority if blocked: finance B, then terms C, then proof D. All clear maps to A."


class Team(TypedDict, total=False):
    rows: list
    edits: dict
    finance: list
    terms: list
    proof: list
    lead: list


def build(model):
    def worker(role):
        def run(state):
            edit = state["edits"].get(role, {})
            instruction = TASKS[role] + " " + edit.get("instruction", "") + " " + INVARIANT
            inputs = []
            for i, row in enumerate(state["rows"]):
                fact = (
                    row[SOURCES[role]]
                    if role != "lead"
                    else {r: ("clear" if state[r][i]["vote"] == "A" else "blocked") for r in ROLES[:3]}
                )
                evidence = {"input": fact}
                if edit.get("tool"):
                    evidence[TOOLS[role]] = read_tool(role, fact)
                inputs.append(evidence)
            replies = model.choose(
                instruction,
                [json.dumps(x, ensure_ascii=False) for x in inputs],
                "ABCD" if role == "lead" else "AB",
            )
            return {role: [{**x, "vote": y} for x, y in zip(inputs, replies, strict=True)]}

        return run

    graph = StateGraph(Team)
    for role in ROLES:
        graph.add_node(role, worker(role))
    for role in ROLES[:3]:
        graph.add_edge(START, role)
    graph.add_edge(list(ROLES[:3]), "lead")
    graph.add_edge("lead", END)
    return graph.compile()


def evaluate(graph, rows, edits):
    # Labels and grading metadata never reach a voting agent.
    public = [{key: r[key] for key in SOURCES.values()} for r in rows]
    state = graph.invoke({"rows": public, "edits": edits})
    return {r["id"]: {role: state[role][i] for role in ROLES} for i, r in enumerate(rows)}


def score(rows, traces):
    guesses = [traces[r["id"]]["lead"]["vote"] for r in rows]
    return dict(
        n=len(rows),
        correct=sum(r["target"] == g for r, g in zip(rows, guesses)),
        false_clear=sum(r["target"] != "A" and g == "A" for r, g in zip(rows, guesses)),
    )


def promote(old, new):
    if new["false_clear"] > old["false_clear"]:
        return "risk"
    return "keep" if new["correct"] > old["correct"] else "rollback"


def critique(model, fit, traces, active, seen):
    # Only training examples inform diagnosis. Check lead against messages it actually received.
    errors = {}
    for r in fit:
        trial = traces[r["id"]]
        reported = next((v for k, v in zip(ROLES, "BCD") if trial[k]["vote"] == "B"), "A")
        for role, expected in zip(ROLES, r["gold"] + reported):
            decision = trial[role]
            if decision["vote"] != expected:
                errors.setdefault(role, []).append(dict(id=r["id"], **decision, expected=expected))
    if not errors:
        return None
    role = max(errors, key=lambda k: (k not in seen, len(errors[k])))
    samples = errors[role][:4]
    context = {
        "job": TASKS[role],
        "current": active.get(role, {}),
        "mismatches": samples,
        "available_helper": TOOLS[role],
    }
    explanation = model.write(
        "As an incident reviewer, summarize the observed error pattern in one short English sentence. No speculation, no chain of thought.",
        json.dumps(context),
    )
    context["lesson"] = explanation
    use = model.choose(
        "Select one action to reduce these errors. A = add a read-only helper and revise the instruction. B = revise the instruction alone. Reply A or B.",
        [json.dumps(context)],
        "AB",
    )[0]
    context["helper_enabled"] = use == "A"
    instruction = model.write(
        "Write one improved English instruction for this worker, under 45 words. Generalize beyond the examples. Retain the original letter meanings. No examples, no Markdown. Output only the new instruction.",
        json.dumps(context),
    )
    return dict(
        role=role,
        examples=[x["id"] for x in samples],
        lesson=explanation,
        edit={"instruction": instruction, "tool": use == "A"},
    )


def experiment(model, rows, rounds=3):
    graph = build(model)
    fit, gate, test = ([r for r in rows if r["split"] == part] for part in ("fit", "gate", "test"))
    active = {}
    history = []
    seen = set()
    baseline = evaluate(graph, fit + gate, {})
    parent = baseline
    current = 0
    for idx in range(1, rounds + 1):
        idea = critique(model, fit, parent, active, seen)
        if not idea:
            break
        seen.add(idea["role"])
        candidate = {**active, idea["role"]: idea["edit"]}
        traces = evaluate(graph, fit + gate, candidate)
        old, new = score(gate, parent), score(gate, traces)
        result = promote(old, new)
        history.append(
            dict(
                version=idx, parent=current, **idea, before=old, after=new, result=result, traces=traces
            )
        )
        if result == "keep":
            active, parent, current = candidate, traces, idx
        print("round", idx, idea["role"], old, new, result, flush=True)
    # Freeze the selected revision before running either held-out arm.
    original = evaluate(graph, test, {})
    final = evaluate(graph, test, active)
    return dict(
        tasks=TASKS,
        rows=rows,
        baseline=baseline,
        rounds=history,
        selected=current,
        active=active,
        test=dict(
            before=score(test, original), after=score(test, final), original=original, final=final
        ),
    )
