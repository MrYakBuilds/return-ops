"""Run from the project root after installing requirements described in study/LEAD.md."""

import gc
import json
import os
import time
from pathlib import Path

import torch
import transformers
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

from .coordinator import audit, evaluate, freeze, priority, suite
from .fetch_leads import weights

fixture = freeze(json.loads(Path("web/repair.json").read_text(encoding="utf8")))


class Coordinator:
    def __init__(self, path, quantized):
        self.tok = AutoTokenizer.from_pretrained(path, padding_side="left")
        kwargs = dict(dtype=torch.float16, device_map={"": 0}, attn_implementation="sdpa")
        if quantized:
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16
            )
        self.net = AutoModelForCausalLM.from_pretrained(path, **kwargs).eval()
        self.letters = []
        for c in "ABCD":
            ids = self.tok.encode(c, add_special_tokens=False)
            assert len(ids) == 1
            self.letters.extend(ids)
        self.n = 0

    def batch(self, system, inputs):
        chats = [
            self.tok.apply_chat_template(
                [{"role": "system", "content": system}, {"role": "user", "content": x}],
                add_generation_prompt=True,
                tokenize=False,
                enable_thinking=False,
            )
            for x in inputs
        ]
        return self.tok(chats, add_special_tokens=False, padding=True, return_tensors="pt").to("cuda")

    @torch.inference_mode()
    def choose(self, system, inputs):
        result = ""
        for i in range(0, len(inputs), 4):
            b = self.batch(system, inputs[i : i + 4])
            logits = self.net(**b, logits_to_keep=1, use_cache=False).logits[:, -1, self.letters]
            if not torch.isfinite(logits).all():
                raise ValueError("nonfinite scores")
            result += "".join("ABCD"[x] for x in logits.argmax(-1).tolist())
        self.n += len(inputs)
        return result

    @torch.inference_mode()
    def write(self, system, content, limit=88):
        b = self.batch(system, [content])
        ids = self.net.generate(
            **b, max_new_tokens=limit, do_sample=False, pad_token_id=self.tok.eos_token_id
        )
        answer = self.tok.decode(ids[0, b.input_ids.size(1) :], skip_special_tokens=True).strip()
        if not answer or "<think>" in answer:
            raise ValueError("missing concise edit")
        return answer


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
