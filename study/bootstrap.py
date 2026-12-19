"""Run once on a fresh Colab GPU session. No Drive or credentials needed."""

import os

from huggingface_hub import snapshot_download

os.environ["HF_HUB_DISABLE_PROGRESS_BARS"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_XET"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
MODEL_ID = "Qwen/Qwen3-4B-Instruct-2507"
WEIGHTS = snapshot_download(
    MODEL_ID,
    revision="cdbee75f17c01a7cc42f958dc650907174af0554",
    token=False,
    allow_patterns=["*.safetensors", "*.json", "*.jinja", "*.txt"],
    max_workers=3,
)
print("Weights ready", MODEL_ID, os.path.basename(WEIGHTS))
