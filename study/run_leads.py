"""Run from the project root after installing requirements described in study/LEAD.md."""

import gc
import json
import os
import time
from pathlib import Path

import torch
import transformers

from .coordinator import audit, evaluate, freeze, priority, suite
from .fetch_leads import weights
from .inference import Coordinator

fixture = freeze(json.loads(Path("web/repair.json").read_text(encoding="utf8")))


quantized = torch.cuda.get_device_properties(0).total_memory < 36 * 1024**3
report = dict(
    gpu=torch.cuda.get_device_name(),
    precision="NF4" if quantized else "FP16",
    torch=str(torch.__version__),
    transformers=transformers.__version__,
    fixture=fixture,
    fit=suite("fit"),
    gate=suite("gate"),
    test=suite("test"),
    runs={},
)
for split, rows in (("cases", fixture["cases"]), ("test", report["test"])):
    votes = "".join(priority(x["bits"]) for x in rows)
    report[split + "_fixed"] = dict(votes=votes, **evaluate(rows, votes))
for name, path in weights.items():
    torch.manual_seed(41)
    print("Loading", name, report["precision"], flush=True)
    agent = Coordinator(path, quantized)
    start = time.monotonic()
    measured = audit(agent, fixture)
    measured.update(
        seconds=round(time.monotonic() - start, 2), revision=os.path.basename(path), calls=agent.n
    )
    report["runs"][name] = measured
    print(
        name,
        [(k, x["cases"]["correct"], x["test"]["correct"]) for k, x in measured["trials"].items()],
        flush=True,
    )
    Path("coordinator.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    del agent
    gc.collect()
    torch.cuda.empty_cache()
