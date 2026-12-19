"""From the repository root in a fresh CUDA environment."""

import json
import os
from pathlib import Path

import torch
import transformers
from huggingface_hub import snapshot_download

from .inference import Coordinator
from .inquiry import archive, run

path20 = snapshot_download(
    "Qwen/Qwen3-14B",
    revision="40c069824f4251a91eefaf281ebe4c544efd3e18",
    allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
    token=False,
    max_workers=4,
)

history = archive(
    json.loads(Path("web/repair.json").read_text(encoding="utf8")),
    json.loads(Path("web/coordinator.json").read_text(encoding="utf8"))["fixture"],
)


class Reader(Coordinator):
    choices = "AB"


torch.manual_seed(41)
model = Reader(path20, True)
result = run(model, history)
result.update(
    model="Qwen/Qwen3-14B",
    revision=os.path.basename(path20),
    gpu=torch.cuda.get_device_name(),
    precision="NF4",
    torch=str(torch.__version__),
    transformers=transformers.__version__,
    decisions=model.n,
)
Path("inquiry.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
)
print("completed", model.n, flush=True)
