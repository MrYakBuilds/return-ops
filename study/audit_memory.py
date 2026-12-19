"""CPU replay. Uses downloaded counts, verifies the saved run and tests delayed feedback."""

import json
import tempfile
from datetime import date, timedelta
from pathlib import Path

from .memory import metrics, run_stream, trigger
from .vault import append, connect, recall


class Saved:
    def __init__(self, r):
        self.calls = iter([x["action"] for x in r["daily"] if "action" in x])
        self.notes = iter([x["note"] for x in r["events"] if x["accepted"]])

    def choose(self, *args):
        return next(self.calls)

    def write(self, *args, **kwargs):
        return next(self.notes)


def audit(counts, run):
    assert counts["sources"] == run["sources"]
    out = {}
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "policy.sqlite"
        db = connect(path)
        for key, stream in counts["streams"].items():
            result = run["streams"][key]
            assert result == run_stream(stream, Saved(result))
            for snapshot in result["bank"]:
                append(db, key, snapshot)
        db.close()
        db = connect(path)
        for key, stream in counts["streams"].items():
            result = run["streams"][key]
            days = result["daily"]
            # Post-hoc sensitivity, with observation starting on day three.
            # The first two days are the only fit data. No prior updates before first signal.
            gaps = [metrics(stream[x["day"]], result["bank"][0]["model"])["gap"] for x in days]
            first = {
                str(t): next(
                    (
                        days[i]["day"]
                        for i in range(3, len(days) - 28)
                        if trigger(gaps[i - 1 : i + 1], t)
                    ),
                    None,
                )
                for t in [10, 20, 30, 50]
            }
            delays = {}
            for lag in (0, 7, 30, 60):
                n = ok = 0
                for x in days[4:]:
                    when = date.fromisoformat(x["day"]) - timedelta(days=lag)
                    known = max(when.isoformat(), days[2]["day"])
                    v = recall(db, key, x["day"], known)
                    y = metrics(stream[x["day"]], v["model"])
                    if not lag:
                        assert all(x[k] == v for k, v in y.items())
                    n += y["n"]
                    ok += y["correct"]
                delays[str(lag)] = dict(n=n, correct=ok)
            out[key] = dict(first=first, delays=delays)
        db.close()
    return out


if __name__ == "__main__":
    raw = json.loads(Path("counts.json").read_text(encoding="utf8"))
    logged = json.loads(Path("memory.json").read_text(encoding="utf8"))
    print(json.dumps(audit(raw, logged), indent=2))
