"""Prepare a fresh CUDA runtime. Public model files only."""

import os

import torch
from huggingface_hub import snapshot_download

print(torch.cuda.get_device_name(), flush=True)
models = ["Qwen/Qwen3-4B-Instruct-2507", "Qwen/Qwen3-14B"]
weights = {}
for key in models:
    weights[key] = snapshot_download(
        key,
        revision="cdbee75f17c01a7cc42f958dc650907174af0554"
        if "4B-Instruct" in key
        else "40c069824f4251a91eefaf281ebe4c544efd3e18",
        allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
        token=False,
        max_workers=4,
    )
    print(key, os.path.basename(weights[key]), flush=True)
