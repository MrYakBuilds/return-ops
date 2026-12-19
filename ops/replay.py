"""Build a public read-only snapshot from fixed fixtures, never an operator DB."""

import json
from pathlib import Path

from .__main__ import demo


def render():
    data = demo()
    for phase in ("initial", "final"):
        for item in data[phase]:
            for entry in item["events"]:
                del entry["stamp"]
                if entry["action"] in ("exceptions", "review"):
                    entry["detail"] = {}
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


if __name__ == "__main__":
    Path("web/replay.json").write_text(render(), encoding="utf-8", newline="\n")
