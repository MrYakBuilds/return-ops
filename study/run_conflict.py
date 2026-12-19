"""Run on Linux with zic, CUDA and the same dependencies as study.run_memory."""

import json
import os
from pathlib import Path

import torch
import transformers
from huggingface_hub import snapshot_download

from .conflict import study
from .inference import Coordinator
from .tz_source import sources


class Triage(Coordinator):
    choices = "ABC"


official, mirror, manifest = sources()
path20 = snapshot_download(
    "Qwen/Qwen3-4B-Instruct-2507",
    revision="cdbee75f17c01a7cc42f958dc650907174af0554",
    allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
    token=False,
)
agent = Triage(path20, False)
result = study(official, mirror, agent)
result.update(
    sources=manifest,
    model="Qwen/Qwen3-4B-Instruct-2507",
    revision=os.path.basename(path20),
    gpu=torch.cuda.get_device_name(),
    torch=str(torch.__version__),
    transformers=transformers.__version__,
    calls=agent.n,
)
Path("conflict.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
print(result["totals"], result["scores"], flush=True)
