"""Run after python -m study.tlc in a fresh CUDA environment."""

import json
import os
from pathlib import Path

import torch
import transformers
from huggingface_hub import snapshot_download

from .inference import Coordinator
from .memory import run_all


class Triage(Coordinator):
    choices = "ABC"


model = "Qwen/Qwen3-4B-Instruct-2507"
weights = snapshot_download(
    model,
    revision="cdbee75f17c01a7cc42f958dc650907174af0554",
    allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
    token=False,
)
agent = Triage(weights, False)
data = json.loads(Path("counts.json").read_text(encoding="utf8"))
result = run_all(data, agent)
result.update(
    model=model,
    revision=os.path.basename(weights),
    gpu=torch.cuda.get_device_name(),
    torch=str(torch.__version__),
    transformers=transformers.__version__,
    calls=agent.n,
)
Path("memory.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
