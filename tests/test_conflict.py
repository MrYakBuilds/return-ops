import json
import unittest
from pathlib import Path

from study.conflict import lookup, measure, probes, resolve_case, score, unavailable
from study.recheck import followup, grade
from study.retention import answer, assess


def load(name):
    return json.loads(Path("web/" + name + ".json").read_text(encoding="utf8"))


class Conflict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = load("conflict")
        cls.b = load("recheck")
        cls.index = cls.a["index"]

    def test_reversal(self):
        zone = self.index["Asia/Beirut"]
        self.assertEqual(
            [lookup(zone, v, "2023-04-01") for v in ("2023a", "2023b", "2023c")], [180, 120, 180]
        )
        self.assertEqual(zone["alias"]["2023a"], zone["alias"]["2023c"])
        self.assertNotEqual(zone["alias"]["2023a"], zone["alias"]["2023b"])

    def test_omitted_knowledge(self):
        req = (self.index, "Asia/Beirut", "2023-04-01", "2023b")
        self.assertEqual(answer(*req, "latest", False)["status"], "abstain")
        self.assertEqual(answer(*req, "latest", True)["reads"], 1)
        saved = answer(*req, "exception", False)
        self.assertEqual((saved["reads"], saved["offset_minutes"]), (0, 120))
        self.assertEqual(
            answer(self.index, "Asia/Gaza", "2026-01-01", "2024b", "fifo")["status"], "abstain"
        )
        with self.assertRaises(LookupError):
            lookup(self.index["Asia/Gaza"], "2023a", "2023-01-01T11:00:00")

    def test_no_fallback_on_unavailable(self):
        case = next(r for r in self.a["rows"] if r["group"] == "reversal")
        for action in "ABC":
            v = resolve_case(case, action, unavailable, verified=True)
            self.assertEqual(v, dict(value=None, read=True, source=None))
        with self.assertRaises(ValueError):
            resolve_case(case, "unknown", unavailable)

    def test_index(self):
        self.assertEqual(measure(self.index), self.a["totals"])
        self.assertEqual(assess(self.index), load("retention"))
        for v in self.index.values():
            self.assertEqual(list(v["alias"]), list(self.a["sources"]))
            for seq in v["schedules"]:
                self.assertEqual(seq[0][0], 0)
                self.assertTrue(all(a[0] < b[0] and a[1] != b[1] for a, b in zip(seq, seq[1:])))

    def test_first(self):
        r = self.a["rows"]
        self.assertEqual(self.a["calls"], 2 * len(r))

        def reader(z, d, v):
            return lookup(self.index[z], v, d)

        for saved, generated in zip(r, probes(self.index), strict=True):
            self.assertEqual({k: saved[k] for k in generated}, generated)
            self.assertEqual(saved["answer"], reader(saved["zone"], saved["day"], saved["want"]))
        for k, v in self.a["scores"].items():
            self.assertEqual(v, score(r, k, reader))

    def test_second(self):
        rows = self.b["rows"]
        used = {(x["zone"], x["day"]) for x in self.a["rows"]}
        self.assertEqual(self.b["calls"], 3 * len(rows))
        for r, gen in zip(rows, followup(self.index, self.a["rows"]), strict=True):
            self.assertNotIn((r["zone"], r["day"]), used)
            self.assertEqual({k: r[k] for k in gen}, gen)
            self.assertEqual(r["answer"], lookup(self.index[r["zone"]], r["want"], r["day"]))
        for k, v in self.b["scores"].items():
            self.assertEqual(grade(rows, k, self.index), v)
        self.assertEqual(
            self.b["scores"]["offline"]["valid"] + self.b["scores"]["offline"]["abstain"], len(rows)
        )
