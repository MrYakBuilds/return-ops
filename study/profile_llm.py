"""Compare Qwen routing with the same historical inputs in opposite display orders."""

import json
from pathlib import Path

from study.esci import LARGE, Matcher
from study.profiles import BANDS, NAMES, replay

PROMPT = """Pick a retail forecasting expert for the upcoming week. The band describes recent order frequency. Each expert has an earlier and recent 3-week average relative error gap, lower is better. A flag means persistent relative deterioration. Pick the specialist with the best expected performance now. Output only its letter A, B or C."""


def prompt(r, order):
    lines = ["Band: " + BANDS[r["band"]]]
    for letter, i in zip("ABC", order, strict=True):
        lines.append(
            f"{letter} {NAMES[i]} earlier={r['old'][i]:.4f} recent={r['recent'][i]:.4f} flag={r['alerts'][i]}"
        )
    return "\n".join(lines)


class Selector(Matcher):
    choices = "ABC"


def collect_votes():
    d = json.loads(Path("weekly.json").read_text())
    records = replay(d["weeks"])
    model = Selector(LARGE)
    runs = []
    for order in [(0, 1, 2), (2, 1, 0)]:
        labels = model.choose(PROMPT, [prompt(r, order) for r in records])
        runs.append([order["ABC".index(letter)] for letter in labels])
    d["votes"] = list(zip(*runs, strict=True))
    Path("profiles.json").write_text(json.dumps(d, separators=(",", ":")) + "\n")
    print(model.n, flush=True)


if __name__ == "__main__":
    collect_votes()
