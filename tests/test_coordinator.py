import json
import unittest
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory

from ops.coordinator import coordinate
from ops.desk import Desk
from ops.ledger import from_files, ingest, initialize
from ops.policy import Book
from study.coordinator import KEYS, alternatives, evaluate, freeze, judge, priority, suite


class Contract(unittest.TestCase):
    def test_all_orders(self):
        for x in suite("fit"):
            for order in permutations(range(3)):
                votes = {KEYS[i]: ("pass" if x["bits"][i] == "0" else "escalate") for i in order}
                for pick in "ABCD":
                    out = coordinate(votes, lambda _: {"route": pick})
                    self.assertEqual(out["priority"], x["target"])
                    self.assertEqual(out["result"] == "agree", pick == x["target"])
                    self.assertEqual(out["owner"] == "reviewer", x["bits"] == "000")

    def test_malformed_and_missing(self):
        self.assertEqual(coordinate({}, None)["result"], "incomplete")
        reports = dict.fromkeys(KEYS, "pass")
        reports["finance"] = "unavailable"
        self.assertEqual(coordinate(reports, None)["owner"], "supervisor")
        reports["finance"] = "escalate"
        for bad in [None, {"route": "E"}, {"route": "A", "action": "pay"}]:
            out = coordinate(reports, lambda _: bad)
            self.assertEqual(out["owner"], "finance")
            self.assertEqual(out["result"], "unavailable")
        with self.assertRaises(ValueError):
            priority("1000")

    def test_app(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "flow.db"
            initialize(path)
            ingest(path, "SHOP", "OPS", from_files("fixtures/orders.csv", "fixtures/claims.csv"))

            def reviewer(role, facts):
                return {"action": "pass", "basis": "clear"}

            reviewer.lead = lambda _: {"route": "A"}
            d = Desk(path, Book.read("fixtures/policies.json"), reviewer)
            held = d.analyze("SHOP", "RT-101", "OPS", 0)
            self.assertEqual(held["report"]["coordination"]["result"], "override")
            self.assertEqual(held["report"]["owner"], "finance")
            self.assertEqual(held["state"], "exceptions")
            reviewer.lead = lambda _: {"route": "D"}
            conflict = d.analyze("SHOP", "RT-104", "OPS", 0)["report"]
            self.assertIn("policy_conflict", conflict["issues"])
            self.assertEqual(conflict["coordination"]["proposed"], "D")
            self.assertEqual(conflict["owner"], "policy")
            reviewer.lead = lambda _: {"route": "B"}
            held = d.analyze("SHOP", "RT-103", "OPS", 0)
            self.assertEqual(held["report"]["owner"], "supervisor")
            self.assertEqual(held["report"]["issues"], ["lead_review"])
            reviewer.lead = lambda _: {"route": "A"}
            clean = d.analyze("SHOP", "RT-103", "OPS", 1)
            self.assertEqual(clean["state"], "review")

    def test_data(self):
        f = freeze(json.loads(Path("web/repair.json").read_text(encoding="utf8")))
        self.assertEqual(len(f["cases"]), 16)
        self.assertEqual(sum(r["recorded"] == r["target"] for r in f["cases"]), 5)
        self.assertEqual(sum(r["priority"] == r["target"] for r in f["cases"]), 15)
        self.assertEqual(len(set(r["text"] for k in ["fit", "gate", "test"] for r in suite(k))), 48)
        self.assertEqual(len(alternatives(f["old"])), 4)
        self.assertEqual(
            judge({"correct": 1, "false_clear": 0}, {"correct": 5, "false_clear": 1}), "risk"
        )

    def test_results(self):
        r = json.loads(Path("web/coordinator.json").read_text(encoding="utf8"))
        self.assertEqual(
            r["fixture"], freeze(json.loads(Path("web/repair.json").read_text(encoding="utf8")))
        )
        self.assertEqual(len(r["runs"]), 2)
        for split in ["fit", "gate", "test"]:
            self.assertEqual(r[split], suite(split))

        def verify(rows, out):
            self.assertEqual(
                {k: v for k, v in out.items() if k != "votes"}, evaluate(rows, out["votes"])
            )

        for split, rows in [("cases", r["fixture"]["cases"]), ("test", r["test"])]:
            fixed = r[split + "_fixed"]
            self.assertEqual(fixed["votes"], "".join(priority(x["bits"]) for x in rows))
            verify(rows, fixed)
        for run in r["runs"].values():
            current = 0
            parent = run["initial"]
            verify(r["gate"], parent)
            self.assertEqual(len(run["iterations"]), 3)
            for a in run["iterations"]:
                self.assertEqual(a["parent"], current)
                self.assertEqual(a["result"], judge(parent, a["gate"]))
                verify(r["fit"], a["fit"])
                verify(r["gate"], a["gate"])
                if a["result"] == "keep":
                    current = a["revision"]
                    parent = a["gate"]
            self.assertEqual(run["selected"], current)
            if current == 0:
                self.assertEqual(run["trials"]["selected"], run["trials"]["original"])
            for trial in run["trials"].values():
                verify(r["fixture"]["cases"], trial["cases"])
                verify(r["test"], trial["test"])
