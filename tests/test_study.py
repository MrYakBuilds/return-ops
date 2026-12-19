import json
import unittest
from pathlib import Path

from study.cases import cases
from study.loop import ROLES, build, critique, evaluate, promote, read_tool, score


class Fake:
    def choose(self, system, bodies, choices):
        for body in bodies:
            assert '"gold"' not in body and '"target"' not in body
        return ["A"] * len(bodies)

    def write(self, system, body):
        return "Check the facts."


class Study(unittest.TestCase):
    def test_repair(self):
        from study.repair import fresh_cases

        d = json.loads(Path("web/repair.json").read_text())
        self.assertEqual(d["rows"], cases()[:24] + fresh_cases())
        previous = d["baseline"]
        selected = 0
        memory = {}
        for step in d["rounds"]:
            self.assertEqual(step["parent"], selected)
            self.assertEqual(set(step["traces"]), {r["id"] for r in cases()[:24]})
            self.assertTrue(
                all(c.startswith("F") for v in step["changes"].values() for c in v["cases"])
            )
            self.assertEqual(step["before"], score(cases()[12:24], previous))
            self.assertEqual(step["after"], score(cases()[12:24], step["traces"]))
            self.assertEqual(step["result"], promote(step["before"], step["after"]))
            if step["result"] == "keep":
                previous = step["traces"]
                selected = step["version"]
                memory.update(step["changes"])
        self.assertEqual(selected, d["selected"])
        self.assertEqual(memory, d["active"])
        for arm, stat in [("original", "before"), ("final", "after")]:
            self.assertEqual(score(fresh_cases(), d["test"][arm]), d["test"][stat])
        final = d["test"]["final"]
        for i, k in enumerate(ROLES[:3]):
            self.assertEqual(
                sum(final[x["id"]][k]["vote"] == x["gold"][i] for x in fresh_cases()), [16, 15, 16][i]
            )

        def dispatch(r):
            return next((code for role, code in zip(ROLES, "BCD") if r[role]["vote"] == "B"), "A")

        self.assertEqual(sum(dispatch(final[x["id"]]) == x["target"] for x in fresh_cases()), 15)

    def test_retry(self):
        reports = json.loads(Path("web/bridge.json").read_text(encoding="utf-8"))
        retries = json.loads(Path("web/retry.json").read_text())
        missed = {
            r["case"]
            for r in reports
            if r["report"]["issues"] and all(m["action"] == "pass" for m in r["calls"])
        }
        self.assertEqual(missed, {"RT-102", "RT-106"})
        self.assertEqual(missed, {r["case"] for r in retries})
        self.assertTrue(all(r["retry"] == "escalate" for r in retries))

    def test_split(self):
        rows = cases()
        self.assertEqual(len({r["id"] for r in rows}), 36)
        for split in ("fit", "gate", "test"):
            self.assertEqual(sum(r["split"] == split for r in rows), 12)
        self.assertEqual(read_tool("finance", rows[0]["ledger"])["spendable_minor_units"], 4400)

    def test_no_label_access(self):
        team = build(Fake())
        rows = cases()[:12]
        traces = evaluate(team, rows, {})
        for row in rows:
            self.assertEqual(traces[row["id"]]["lead"]["input"], dict.fromkeys(ROLES[:3], "clear"))
        self.assertTrue(critique(Fake(), rows, traces, {}, set())["examples"])

    def test_risk_and_gain(self):
        parent = {"correct": 7, "false_clear": 1}
        self.assertEqual(promote(parent, {"correct": 9, "false_clear": 2}), "risk")
        self.assertEqual(promote(parent, parent), "rollback")
        self.assertEqual(promote(parent, {"correct": 8, "false_clear": 1}), "keep")

    def test_trace(self):
        d = json.loads(Path("web/team-run.json").read_text(encoding="utf-8"))
        self.assertEqual(d["rows"], cases())
        groups = {k: [r for r in d["rows"] if r["split"] == k] for k in ("fit", "gate", "test")}
        parent = d["baseline"]
        current = 0
        active = {}
        for item in d["rounds"]:
            self.assertEqual(item["parent"], current)
            self.assertTrue(all(x.startswith("F") for x in item["examples"]))
            self.assertFalse(any(x.startswith("T") for x in item["traces"]))
            self.assertEqual(score(groups["gate"], parent), item["before"])
            self.assertEqual(score(groups["gate"], item["traces"]), item["after"])
            self.assertEqual(promote(item["before"], item["after"]), item["result"])
            if item["result"] == "keep":
                current = item["version"]
                parent = item["traces"]
                active[item["role"]] = item["edit"]
        self.assertEqual(current, d["selected"])
        self.assertEqual(active, d["active"])
        for arm, stat in [("original", "before"), ("final", "after")]:
            self.assertEqual(score(groups["test"], d["test"][arm]), d["test"][stat])
        for phase in [d["baseline"], d["test"]["original"], d["test"]["final"]] + [
            r["traces"] for r in d["rounds"]
        ]:
            for trial in phase.values():
                self.assertEqual(
                    trial["lead"]["input"],
                    {k: ("clear" if trial[k]["vote"] == "A" else "blocked") for k in ROLES[:3]},
                )

    def test_bridge(self):
        reports = json.loads(Path("web/bridge.json").read_text(encoding="utf-8"))
        self.assertEqual(len(reports), 9)
        for r in reports:
            self.assertEqual(set(m["role"] for m in r["calls"]), {"balance", "terms", "evidence"})
            self.assertTrue(3 <= len(r["calls"]) <= 6)
            self.assertIn(r["report"]["queue"], ["exceptions", "review"])
            self.assertEqual(r["report"]["mode"], "local-model")
