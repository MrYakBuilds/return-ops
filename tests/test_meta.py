import json
import unittest
from pathlib import Path

from study.metacognition import ACTIONS, fit, route, summary, wrong

DATA = json.loads((Path(__file__).resolve().parents[1] / "web/meta.json").read_text())
ROWS = DATA["rows"]
TEST = [r for r in ROWS if r["split"] == "test"]


class MetaTest(unittest.TestCase):
    def test_records(self):
        self.assertEqual(len(ROWS), 640)
        self.assertEqual(len({r["id"] for r in ROWS}), 640)
        self.assertEqual(len(TEST), 320)
        for r in ROWS:
            self.assertIn(r["gold"], {"E", "S", "C", "I"})
            self.assertEqual(len(r["tokens"]), 4)
            self.assertTrue(all(v > 0 for v in r["tokens"]))
            for a in ("draft", "trust", "lookup", "expert"):
                self.assertTrue(0 <= r[a] <= 1)

    def test_no_test_outcome_leak(self):
        train = [r for r in ROWS if r["split"] == "train"]
        self.assertEqual(fit(train), DATA["policy"])
        self.assertEqual(fit(train + [dict(split="test")]), fit(ROWS))
        self.assertEqual(sum(r["n"] for r in fit(train)["risks"]), 320)

    def test_cost_can_select_every_action(self):
        policy = fit(ROWS)
        for i, a in enumerate(ACTIONS):
            fees = [10] * 4
            fees[i] = 0
            self.assertEqual(route(policy, 0.6, 0.8, 2, fees), a)

    def test_break_even_prefers_less_work(self):
        policy = {"cuts": [[0.1, 0.2], [0.1, 0.2]], "risks": [{"errors": [0.25, 0.125, 0.0]}] * 8}
        self.assertEqual(route(policy, 0.5, 0.5, 2, (0, 0.25, 0.5, 1)), "draft")
        self.assertEqual(route(policy, 0.5, 0.5, 2, (0, 0.24, 0.5, 1)), "lookup")
        self.assertEqual(route(policy, 0.5, 0.5, 2, (0, 0.24, 0.48, 1)), "expert")
        self.assertEqual(route(policy, 0.5, 0.5, 2, (0, 0.24, 0.48, 0.47)), "hold")

    def test_hold_is_unanswered(self):
        m = summary(TEST, ["hold"] * 320, 2)
        self.assertEqual((m["answered"], m["errors"], m["rescued"], m["cost"]), (0, 0, 0, 320))

    def test_replay(self):
        actions = [route(DATA["policy"], r["draft"], r["trust"]) for r in TEST]
        m = summary(TEST, actions, 2)
        self.assertEqual(
            m["errors"],
            sum(wrong(r, "draft") for r, a in zip(TEST, actions, strict=True) if a != "hold")
            - m["rescued"]
            + m["harmed"],
        )
        self.assertEqual(m["counts"], [149, 107, 0, 64])
        self.assertEqual((m["errors"], m["cost"]), (47, 163.35))
        fees = (0, 0.05, 0.2, 2)
        delayed = [route(DATA["policy"], r["draft"], r["trust"], 2, fees) for r in TEST]
        self.assertEqual(summary(TEST, delayed, 2, fees)["counts"], [149, 137, 34, 0])

    def test_pilot_and_main_use_different_examples(self):
        pilot = json.loads((Path(__file__).resolve().parents[1] / "web/pilot.json").read_text())
        self.assertEqual(pilot["hashes"], DATA["hashes"])
        self.assertEqual(len(pilot["rows"]), 640)
        self.assertFalse({r["id"] for r in ROWS} & {r["id"] for r in pilot["rows"]})
        self.assertTrue(
            all(r["draft"] > 0.5 and r["lookup"] > 0.5 and r["trust"] < 0.18 for r in pilot["rows"])
        )
