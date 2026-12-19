import json
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from study.memory import fit, merge, metrics, next_day, resolve, run_stream, trigger
from study.vault import append, connect, recall


class Monitor:
    def __init__(self, decision):
        self.decision = decision

    def choose(self, instruction, queries):
        return self.decision

    def write(self, instruction, content, limit):
        return "note"


def fixture(spike):
    rows = {}
    d = "2024-01-01"
    for i in range(45):
        rows[d] = [[7, 1000, 1000 if i in spike else 0]]
        d = next_day(d)
    return rows


class Memory(unittest.TestCase):
    def test_pooled_counts(self):
        raw = [[1, 3, 2], [2, 5, 2], [1, 7, 2]]
        rows = merge([raw])
        self.assertEqual(rows, [[1, 10, 4], [2, 5, 2]])
        m = metrics(raw, fit(rows))
        self.assertEqual(m["brier"], 0.24)
        self.assertEqual(m["correct"], 9)
        self.assertEqual(m, metrics(rows, fit(rows)))
        with self.assertRaises(ValueError):
            merge([[[1, 3, 5]]])

    def test_decision_and_rollback(self):
        self.assertTrue(trigger([-20, -21]))
        self.assertFalse(trigger([-20, 21]))
        self.assertFalse(trigger([19, 20]))
        one = run_stream(fixture([5]), Monitor("A"))
        self.assertEqual(len(one["events"]), 0)
        two = run_stream(fixture([5, 6]), Monitor("A"))
        self.assertEqual(len(two["events"]), 1)
        self.assertFalse(two["events"][0]["accepted"])
        self.assertEqual(len(two["bank"]), 1)
        eager = run_stream(fixture([]), Monitor("B"))
        self.assertTrue(eager["events"])
        self.assertEqual(len(eager["bank"]), 1)

    def test_no_lookahead(self):
        records = fixture(range(5, 45))
        current = run_stream(records, Monitor("A"))
        self.assertEqual(current["bank"][1]["known"], "2024-01-09")
        self.assertEqual(current["daily"][7]["version"], 0)
        self.assertEqual(current["daily"][8]["version"], 1)
        revised = run_stream(fixture(range(5, 17)), Monitor("A"))
        for key in ("events", "bank"):
            self.assertEqual(current[key], revised[key])
        self.assertNotEqual(current["checks"], revised["checks"])

    def test_durable_as_of(self):
        bank = run_stream(fixture(range(5, 45)), Monitor("A"))["bank"]
        with TemporaryDirectory() as folder:
            p = Path(folder) / "policy.db"
            db = connect(p)
            for s in bank:
                append(db, "example", s)
            with self.assertRaises(sqlite3.IntegrityError):
                append(db, "example", bank[0])
            db.close()
            db = connect(p)
            try:
                for d, k, index in [
                    ("2024-01-06", "2024-01-06", 0),
                    ("2024-01-06", "2024-01-09", 1),
                    ("2024-01-04", "2024-01-31", 0),
                ]:
                    self.assertEqual(recall(db, "example", d, k), bank[index])
                    self.assertEqual(recall(db, "example", d, k), resolve(bank, d, k))
                with self.assertRaises(LookupError):
                    recall(db, "other", d, k)
                with self.assertRaises(LookupError):
                    recall(db, "example", d, "2024-01-02")
            finally:
                db.close()

    def test_real_run(self):
        data = json.loads(Path("web/memory.json").read_text())
        stress = json.loads(Path("web/delays.json").read_text())
        n = 0
        for name, r in data["streams"].items():
            daily = r["daily"]
            counts = sum(x["samples"].get(name, 0) for x in data["sources"])
            self.assertEqual(counts, sum(d["n"] for d in daily))
            for phase, key in [("archive", "old"), ("test", "new")]:
                part = [d for d in daily if d["phase"] == phase]
                for field in ("n", "y", "correct"):
                    self.assertEqual(sum(d[field] for d in part), r["checks"]["versioned"][key][field])
            self.assertEqual(r["checks"]["versioned"]["old"], r["checks"]["frozen"]["old"])
            self.assertEqual(r["checks"]["versioned"]["new"], r["checks"]["overwrite"]["new"])
            self.assertEqual(len(r["bank"]), 1 + sum(e["accepted"] for e in r["events"]))
            for e in r["events"]:
                self.assertEqual(e["guard"], trigger(e["gaps"]))
                self.assertEqual(next_day(e["alert"]), e["validation"])
                self.assertEqual(e["accepted"], e["live"] - e["shadow"] >= 0.002)
            self.assertEqual(
                sum(x["correct"] for x in daily[4:]), stress[name]["delays"]["0"]["correct"]
            )
            n += sum("action" in d for d in daily)
        self.assertEqual(data["calls"], n)
