"""Run the actual Return Ops Desk on its public fixtures with the same real model."""

import json
import tempfile
from pathlib import Path

from ops.desk import Desk
from ops.ledger import from_files, ingest, initialize
from ops.policy import Book


class ModelAdvisor:
    def __init__(self, model):
        self.model = model
        self.messages = []

    def __call__(self, role, facts):
        task = {
            "balance": "Does the claim fit available funds? Compare requested to available.",
            "terms": "Is the policy resolved and the elapsed age within the allowed days?",
            "evidence": "Is required evidence defined and nothing missing?",
        }[role]
        prompt = task + " A = clear. B = escalate. C = inspect the named tool first. Answer one letter."
        choices = "AB" if "observation" in facts else "ABC"
        vote = self.model.choose(prompt, [json.dumps(facts)], choices)[0]
        action, basis = {
            "A": ("pass", "clear"),
            "B": ("escalate", "exception"),
            "C": ("inspect", "incomplete"),
        }[vote]
        self.messages.append(dict(role=role, input=facts, action=action))
        return dict(action=action, basis=basis)


def bridge(model):
    results = []
    with tempfile.TemporaryDirectory() as folder:
        db = Path(folder) / "demo.db"
        initialize(db)
        batch = from_files("fixtures/orders.csv", "fixtures/claims.csv")
        ingest(db, "DEMO", "IMPORT", batch)
        agent = ModelAdvisor(model)
        desk = Desk(db, Book.read("fixtures/policies.json"), agent)
        for claim in batch.claims:
            agent.messages = []
            run = desk.analyze("DEMO", claim.case_id, "OPS", 0)
            results.append({"case": claim.case_id, "calls": agent.messages, "report": run["report"]})
    return results
