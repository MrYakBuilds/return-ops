import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ops.coordinator import audit_terms
from ops.desk import Desk
from ops.ledger import from_files, ingest, initialize
from ops.policy import Book
from study.inquiry import archive, header, promote, route_one, score, synthetic, train, wants
from study.transfer import compare, fresh, lock


class Inquiry(unittest.TestCase):
    def test_reader_cannot_erase_a_conflict(self):
        rows = [dict(ref="P1", days=14, requires=[]), dict(ref="P2", days=21, requires=[])]

        def model(request):
            return {"result": "clear"} if "rows" in request else {"action": "read_terms"}

        trace = audit_terms(model, {}, 3, 2, lambda: rows)
        self.assertEqual(
            (trace["finding"], trace["check"], trace["result"]), ("clear", "conflict", "flag")
        )
        for age, subset, status in [
            (2, [], "missing"),
            (14, rows[:1], "valid"),
            (15, rows[:1], "expired"),
        ]:
            out = audit_terms(model, {}, age, len(subset), lambda: subset)
            self.assertEqual(out["check"], status)
        drift = audit_terms(model, {}, 3, 1, lambda: rows[:1], rows[1:])
        self.assertEqual(drift["result"], "changed")

    def test_transfer(self):
        old = json.loads(Path("web/inquiry.json").read_text(encoding="utf8"))
        saved = json.loads(Path("web/transfer.json").read_text(encoding="utf8"))
        plan = lock(old["fit"], old["gate"])
        self.assertEqual(saved["plan"], plan)
        rows = fresh()
        self.assertEqual(len(rows), 96)
        test = saved["test"]
        recomputed = compare(plan, rows, test["findings"])
        for key in ("base", "edit"):
            calls = test["results"][key]["calls"]
            recomputed["results"][key] = score(rows, calls, test["findings"])
        self.assertEqual(recomputed, test)
        self.assertEqual(test["results"]["learned"]["calls"], test["results"]["selected"]["calls"])
        self.assertTrue(any(len(r["terms"]["limits"]) == 3 for r in rows))

    def test_lazy_policy(self):
        class Fake:
            def choose(self, prompt, queries):
                self.events.append((prompt, queries[0]))
                return next(self.actions)

        fake = Fake()
        saved = {"selected": "edit", "lesson": "look again", "weights": {}}
        row = {
            "bits": "001",
            "terms": {"delivered": "2026-05-01", "filed": "2026-05-04", "limits": [14, 21]},
        }
        fake.events = []
        fake.actions = iter("BAA")
        self.assertEqual(route_one(fake, saved, header(row), lambda: self.fail("unneeded read")), "D")
        self.assertNotIn("limits", fake.events[0][1])
        self.assertIn("look again", fake.events[0][0])
        self.assertEqual(route_one(fake, saved, header(row), lambda: row["terms"]), "C")
        self.assertEqual(len(fake.events), 3)
        self.assertIn("[14, 21]", fake.events[-1][1])

    def test_boundaries(self):
        def forbidden():
            self.fail("reader must not run")

        for payload, expected in [
            ({"action": "skip"}, "skipped"),
            ({"action": "read_terms", "case": "other"}, "unavailable"),
            ({"action": "read_terms"}, "overflow"),
            ({"action": "approve"}, "unavailable"),
        ]:
            trace = audit_terms(lambda _: payload, {}, 3, 9, forbidden)
            self.assertEqual(trace["result"], expected)
            self.assertEqual(trace["reads"], 0)

        def loop(_):
            return {"action": "read_terms"}

        self.assertEqual(audit_terms(loop, {}, 2, 1, lambda: [])["result"], "changed")
        trace = audit_terms(loop, {}, 2, 1, lambda: [{"ref": "P"}])
        self.assertEqual(trace["result"], "unavailable")
        self.assertEqual(trace["reads"], 1)

    def test_local_dispatch(self):
        seen = []

        def specialist(role, facts):
            return {"action": "pass", "basis": "clear"}

        def lead(votes):
            return {"route": "D"}

        def inspect(payload):
            seen.append(payload)
            if "rows" in payload:
                return {"result": "flag"}
            return {"action": "read_terms"}

        specialist.lead = lead
        lead.investigate = inspect
        with TemporaryDirectory() as folder:
            path = Path(folder) / "pilot.db"
            initialize(path)
            ingest(path, "SHOP", "OPS", from_files("fixtures/orders.csv", "fixtures/claims.csv"))
            d = Desk(path, Book.read("fixtures/policies.json"), specialist)
            result = d.analyze("SHOP", "RT-102", "OPS", 0)
            report = result["report"]
            self.assertEqual(set(seen[0]), {"age", "votes", "clauses"})
            self.assertEqual(set(seen[1]["rows"][0]), {"ref", "start", "end", "requires", "days"})
            self.assertEqual(report["coordination"]["inquiry"]["refs"], ["CN-H2"])
            self.assertEqual(report["owner"], "policy")
            self.assertEqual(result["state"], "exceptions")
            self.assertIn("missing_proof", report["issues"])
            self.assertEqual(d.analyze("SHOP", "RT-101", "OPS", 0)["report"]["owner"], "finance")
            self.assertEqual(len(seen), 2)

    def test_hidden_evidence(self):
        for split in ("fit", "gate", "test"):
            rows = synthetic(split)
            self.assertTrue(
                any(header(r) == header(s) and r["target"] != s["target"] for r in rows for s in rows)
            )
            for r in rows:
                self.assertNotIn("limits", header(r))
                self.assertNotIn("target", header(r))
        old = dict(utility=3, harmed=0, false_clear=0, missed=0)
        for metric in ("missed", "harmed", "false_clear"):
            self.assertFalse(promote(old, dict(old, utility=4, **{metric: 1})))

    def test_saved_run(self):
        def load(name):
            return json.loads(Path(f"web/{name}.json").read_text(encoding="utf8"))

        data = load("inquiry")
        fit = data["fit"]
        self.assertEqual(dict(train(fit["rows"], fit["findings"])), data["weights"])
        parent = "base"
        gate = data["gate"]["results"]
        for step in data["changes"]:
            name = step["candidate"]
            self.assertEqual(step["parent"], parent)
            self.assertEqual(step["accepted"], promote(gate[parent], gate[name]))
            if step["accepted"]:
                parent = name
        self.assertEqual(parent, data["selected"])
        for key in ("fit", "gate", "test", "archive"):
            part = data[key]
            rows = part["rows"]
            expected = (
                archive(load("repair"), load("coordinator")["fixture"])
                if key == "archive"
                else synthetic(key)
            )
            self.assertEqual(rows, expected)
            for name, summary in part["results"].items():
                if name in data["weights"]:
                    self.assertEqual(summary["calls"], wants(rows, data["weights"][name]))
                self.assertEqual(score(rows, summary["calls"], part["findings"]), summary)
            self.assertEqual(part["results"]["skip"]["reads"], 0)
            self.assertEqual(part["results"]["always"]["reads"], len(rows))
            if key != "fit":
                self.assertIn(parent, part["results"])
