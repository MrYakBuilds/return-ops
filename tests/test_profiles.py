import json
import unittest
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

from study.profiles import compare, profile, replay, scores

DATA = json.loads((Path(__file__).resolve().parents[1] / "web/profiles.json").read_text())
W = DATA["weeks"]


class ProfileTest(unittest.TestCase):
    def test_archive(self):
        self.assertEqual(len(W), 68)
        self.assertEqual(len(DATA["votes"]), 180)
        self.assertTrue(all(len(v) == 2 and set(v) <= {0, 1, 2} for v in DATA["votes"]))
        self.assertEqual(sum(g["n"] for w in W[8:] for g in w["groups"]), 171826)
        for j, w in enumerate(W):
            self.assertEqual(date.fromisoformat(w["date"]), date(2010, 8, 16) + timedelta(weeks=j))
            for g in w["groups"]:
                self.assertEqual(set(g), {"n", "actual", "errors", "blend"})
                self.assertEqual(len(g["errors"]), 3)
                self.assertGreater(g["n"], 0)
                self.assertGreaterEqual(min(g["errors"]), 0)

    def test_no_peeking(self):
        for lag in [1, 2, 4]:
            other = deepcopy(W)
            for w in other[31 - lag + 1 :]:
                for g in w["groups"]:
                    g["errors"] = [0, 10000, 10000]
            original = replay(W, lag)
            self.assertEqual(original[:72], replay(other, lag)[:72])
            self.assertTrue(all(r["cut"] == r["t"] - lag for r in original))
        with self.assertRaises(ValueError):
            replay(W, 0)

    def test_shared_shock(self):
        self.assertEqual(scores(dict(errors=[0, 0, 0])), [0, 0, 0])
        self.assertEqual(scores(dict(errors=[2, 3, 4])), scores(dict(errors=[20, 30, 40])))

    def test_single_spike_is_not_a_persistent_alarm(self):
        p = profile([[0, 0.1, 0.2]] * 7 + [[0.45, 0.1, 0.2]], 0)
        self.assertFalse(p["alerts"][0])
        self.assertEqual(p["choice"], 0)

    def test_recover_after_decline(self):
        a, b = [0, 0.04, 0.09], [0.11, 0.05, 0]
        p = profile([a] * 5 + [b] * 3, 0)
        self.assertTrue(p["alerts"][0])
        self.assertEqual(p["choice"], 2)
        self.assertEqual(profile([b] * 5 + [a] * 3, 2)["choice"], 0)

    def test_reference(self):
        rows = replay(W)
        self.assertEqual(sum(sum(r["alerts"]) for r in rows), 44)
        self.assertEqual(
            [(r["t"], r["band"]) for r in rows if r["previous"] != r["choice"]],
            [(8, 2), (18, 2), (60, 2)],
        )
        self.assertEqual(compare(W, rows)["choice"], 1.603499)
        self.assertEqual(compare(W, replay(W, 4))["choice"], 1.60751)
