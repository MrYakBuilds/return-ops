"""Rerun only the original desk's false clears after deterministic validation feedback."""

import json


def retry(model, records):
    feedback = []
    for ticket in records:
        calls = ticket["calls"]
        if not (all(item["action"] == "pass" for item in calls) and ticket["report"]["issues"]):
            continue
        issue = ticket["report"]["issues"][0]
        actor = {"outside_window": "terms", "missing_proof": "evidence", "over_balance": "balance"}[
            issue
        ]
        old = next(x for x in calls if x["role"] == actor)
        observation = dict(previous=old, reviewer_flag=issue)
        lesson = model.write(
            "As a quality reviewer, report the overlooked fact and its effect in one short English sentence.",
            json.dumps(observation),
        )
        fix = model.write(
            "Write a reusable instruction to a returns reviewer to prevent this error. No identifiers or example-specific numbers. Use plain English in one sentence.",
            json.dumps({**observation, "feedback": lesson}),
        )
        response = model.choose(
            "Reassess this case. A = clear, B = escalate. " + fix + " Return one letter.",
            [json.dumps(old["input"])],
            "AB",
        )[0]
        feedback.append(
            dict(
                case=ticket["case"],
                role=actor,
                issue=issue,
                lesson=lesson,
                instruction=fix,
                retry="pass" if response == "A" else "escalate",
            )
        )
    return feedback
