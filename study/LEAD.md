# 三票相同，为什么分给不同的人？

[双语回放](https://mryakbuilds.github.io/fieldnotes-ai/returns/lead.html) · [逐轮输出](../web/coordinator.json) · [上一次实验](../web/repair.json)

**2026-12-19 · Colab Tesla T4 · Qwen3-4B-Instruct-2507 / Qwen3-14B · NF4**

上次 16 张模拟工单，财务、条款、凭证角色分别答对 16、15、16 张。主控只答对 5 张。把三票固定后，可以分清两种错误。

- **汇总时丢掉了已有信息。** N01 三票都通过，原主控却选了财务。N02 只有财务拦截，它却选了条款。原指令已经写出优先级，但记忆中的四个示例只演示 B、B、C、C。整个旧回放也只有 B 和 C。给四个去向各一个示例后，两种模型都能在这 16 张工单上完全遵循三票。示例内容也随之变化，实验没有单独证明是哪一个词造成偏差。
- **交接前丢掉了事实。** N03 和 N07 都只有凭证角色拦截。N07 同时有 14 天、21 天两条冲突的规则，条款角色却报了通过。主控看不到原始条款。任何只依赖这三票的确定性方法都必须给两单相同的答案，因此这组数据最多答对 15 张。应用层要保留条款来源与冲突标记。

## Results

Each cell gives correct routes / total. Parentheses count false clears, where a blocked case was sent to ordinary human review. The previous 4B FP16 run scored **5/16**. It used a different precision and batch size. Use the NF4 rows for within-run comparisons.

| Coordinator | 16 frozen tickets | 24 format probes |
| --- | ---: | ---: |
| Fixed priority | 15/16 (0) | 24/24 (0) |
| 4B legacy prompt | 12/16 (0) | 14/24 (0) |
| 14B legacy prompt | 12/16 (0) | 18/24 (0) |
| 4B remove demos | 4/16 (0) | 14/24 (1) |
| 14B remove demos | 8/16 (0) | 12/24 (0) |
| 4B balanced demos | 15/16 (0) | 21/24 (1) |
| 14B balanced demos | 15/16 (0) | 24/24 (0) |
| 4B explicit checklist | 12/16 (3) | 15/24 (6) |
| 14B explicit checklist | 8/16 (8) | 13/24 (11) |

In both NF4 legacy runs the coordinator mapped all five evidence-only messages to policy. N07 happened to have a policy target. Scoring against the actual handoffs exposes five errors even though only four final destinations were wrong. Balanced demonstrations reduced the handoff error count to zero on those tickets. The balanced prompt is a manual comparison arm. Both automatic searches finished with the legacy prompt.

## What the models changed

The model sees eight development messages and its own errors. It generates a short critique and a replacement instruction. The three editing tasks request a compact rule, demonstrations and an order-independent checklist. Each proposal starts from the last accepted instruction. A separate scoring step requires a strict increase in correct validation routes with no increase in false clears. A rejected edit never becomes the parent.

| Model | Initial validation | R1 | R2 | R3 | Retained |
| --- | ---: | ---: | ---: | ---: | --- |
| 4B | 11/16 | 8 | 10 | 8 | v0 |
| 14B | 14/16 | 12 | 14 | 4 | v0 |

The 4B critique returned only “D” three times. The 14B critique correctly identified an evidence-only case going to policy. Its second edit mislabeled A as finance. Its total score tied the baseline while false clears rose from zero to two. All six candidates were rejected. The prompts changed during the search. Weights stayed frozen.

## Protocol and limits

- [Scoring and prompts](coordinator.py) reconstruct the previous lead's messages and labels from the saved specialist run. A means human review, B finance, C policy and D evidence. Fixed priority uses the first block in B, C, D order. No automatic payments.
- Each of eight possible three-bit votes occurs once in development, twice in validation and three times in the format test. Splits use different role orders and combinations of prose, JSON and lines. The 24 targets come from the priority function, so its perfect format score follows by construction. The 16 tickets are a retrospective diagnostic. These are synthetic examples with repeated vote patterns.
- [Inference](run_leads.py) uses each model's chat template, disables thinking and chooses the highest-scoring first token among A/B/C/D. Edits use greedy text generation. Each model made 288 routing decisions and six text generations. Different tuning histories prevent isolating a pure model-size effect. Short forced choices also limit what this measures.
- The [local workflow](../ops/desk.py) checks the original facts, keeps named votes and logs the proposed and fixed destinations. The optional local lead uses a JSON interface with balanced examples and human review. Colab scored the offline letter-based coordinator. Local integration tests use injected responses. No experimental edit is deployed automatically.

## Reproduce

Use an isolated CUDA environment with PyTorch already installed. This run used torch 2.14.1+cu130. The [download script](fetch_leads.py) pins both public snapshots. Run from the repository root.

```sh
python -m pip install transformers==4.57.6 'accelerate>=1,<2' 'bitsandbytes>=0.46'
python -m study.run_leads
```

The runner writes `coordinator.json` at the root after each model. Check both runs are present. It uses NF4 below 36 GiB GPU memory and FP16 otherwise. Hardware and numerical precision can affect scores. The public replay reads a separate [frozen copy](../web/coordinator.json).

For CPU verification with project dependencies installed, run `python -m unittest discover -s tests`. Tests reconstruct the splits, recompute each score from individual predictions, verify the edit decisions and check all 192 combinations of role order, votes and proposed actions.
