"""Reproduce the GPU study from the repository root with python -m study.run."""

import json
import os
import time
from pathlib import Path
from threading import Lock

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer

from .bootstrap import MODEL_ID, WEIGHTS
from .bridge import bridge
from .cases import cases
from .loop import experiment
from .repair import run_repair
from .retry import retry


class HF:
    def __init__(self):
        self.gate = Lock()
        self.tok = AutoTokenizer.from_pretrained(WEIGHTS, padding_side="left")
        self.model = AutoModelForCausalLM.from_pretrained(
            WEIGHTS, device_map={"": 0}, torch_dtype=torch.float16, attn_implementation="sdpa"
        ).eval()
        self.tokens = self.decisions = self.edits = 0

    def batch(self, system, bodies):
        chats = [
            self.tok.apply_chat_template(
                [dict(role="system", content=system), dict(role="user", content=x)],
                tokenize=False,
                add_generation_prompt=True,
            )
            for x in bodies
        ]
        batch = self.tok(chats, return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
        self.tokens += int(batch.attention_mask.sum())
        return batch

    @torch.inference_mode()
    def choose(self, system, bodies, choices):
        # Mask generation to the allowed first-token letters, with greedy decoding.
        with self.gate:
            ids = [self.tok.encode(c, add_special_tokens=False) for c in choices]
            assert all(len(t) == 1 for t in ids)
            answers = []
            for i in range(0, len(bodies), 8):
                b = self.batch(system, bodies[i : i + 8])
                logits = self.model(**b, use_cache=False, logits_to_keep=1).logits[:, -1, :]
                scores = logits[:, [t[0] for t in ids]]
                if not torch.isfinite(scores).all():
                    raise ValueError("invalid model logits")
                answers.extend(choices[k] for k in scores.argmax(-1).tolist())
            self.decisions += len(answers)
            return answers

    @torch.inference_mode()
    def write(self, system, body):
        with self.gate:
            b = self.batch(system, [body])
            ids = self.model.generate(
                **b, do_sample=False, max_new_tokens=112, pad_token_id=self.tok.eos_token_id
            )
            self.edits += 1
            return self.tok.decode(ids[0, b.input_ids.size(1) :], skip_special_tokens=True).strip()


print("Loading", MODEL_ID, torch.cuda.get_device_name(), flush=True)
torch.manual_seed(41)
runner = HF()
start = time.monotonic()
result = experiment(runner, cases())
result["run"] = dict(
    model=MODEL_ID,
    revision=os.path.basename(WEIGHTS),
    gpu=torch.cuda.get_device_name(),
    torch=str(torch.__version__),
    transformers=transformers.__version__,
    seconds=round(time.monotonic() - start, 2),
    decisions=runner.decisions,
    generations=runner.edits,
    input_tokens=runner.tokens,
)
Path("team-run.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
)
print(result["run"], result["selected"], result["test"]["before"], result["test"]["after"])

reports = bridge(runner)
Path("bridge.json").write_text(
    json.dumps(reports, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
)
run_repair(runner)
feedback = retry(runner, reports)
Path("retry.json").write_text(json.dumps(feedback, indent=2) + "\n", encoding="utf8")
