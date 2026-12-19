# 主控能否发现专家漏判？

[交互回放](https://mryakbuilds.github.io/fieldnotes-ai/returns/inquiry.html) · [首轮输出](../web/inquiry.json) · [复测输出](../web/transfer.json) · [上次失败](LEAD.md)

同样的三票，N03 和 N07 都只要求补凭证。主控先看到角色意见、签收天数和匹配条款数量。查证后，N03 的 7 天期限仍然有效。N07 同时存在 14 天和 21 天两个期限，主控把它从补凭证改派给条款复核。16 张旧工单从 15 张分对提高到 16 张。模型自改版查了 9 次，简单条数规则只查了 1 次，也能纠正 N07。

第一轮中，模型写出的新建议让验证集多答对 1 张，测试集却少答对 4 张。我保留了失败记录，随后把是否查证和如何核算拆开。第二轮 96 张模拟工单中，学习策略查了 50 次，由模型核对时分对 87 张，由程序核对时分对 96 张。按业务优先级筛选再核算的基线只查了 48 次，分对 96 张。模拟答案也由相同的业务定义产生，不能据此推算真实店铺的准确率。

## What changed after six rejected edits

I kept the route definitions fixed and made the decision to request evidence trainable. The design borrows feedback memory from [Reflexion](https://arxiv.org/abs/2303.11366), selective retrieval from [Self-RAG](https://arxiv.org/abs/2310.11511) and trajectory-based revision from [GEPA](https://arxiv.org/abs/2507.19457). These are design influences. I did not train Self-RAG tokens or run a full GEPA optimizer. [Research on intrinsic self-correction](https://arxiv.org/abs/2310.01798) motivated independent checks against labeled outcomes.

**Google Colab · Tesla T4 · Qwen3-14B · NF4**. Two runs used the same frozen model snapshot. The first scored 344 binary decisions and generated one short recommendation. The second scored 288 binary decisions. The first-token choice is restricted to A/B. For lookup, A requests the tool. For reading, A reports a policy issue. Financial holds always take priority. A policy finding may upgrade a proof request or ordinary human review to policy review. Existing holds cannot be removed.

## 1. A prompt that passed validation and failed transfer

The 16 archived cases use saved model votes. New cases use simulated specialist votes with deliberate policy misses. In the first study, each group contains eight scenarios including expired limits, missing policy, duplicate clauses, conflicts, three clear votes and existing objections. The 40 development, 24 validation and 48 test examples reuse templates with different dates and base limits. They are correlated synthetic cases.

For offline comparisons I obtained lookup decisions before exposing any limits, then ran the reader on every ticket as a control. Each policy sees a finding only when it requests the tool. Reported reads count selected actions. These counts do not represent actual GPU cost savings. The single-case [route_one](inquiry.py) path calls the reader lazily. Its tests inject replies.

A correct route earns 1 point and each lookup costs 0.1 by design. Fixes and spoiled decisions are relative to votes alone. A false clear sends a blocked case to ordinary review. The model saw at most eight development examples where its lookup decision lost utility and proposed this edit:

> Call read_terms when clauses > 0 and age is low.

The advice improved validation from 19/24 to 20/24 with 21 → 18 reads. The competing learned policies scored 22/24 but each spoiled one correct ticket, compared with zero for the retained edit. Promotion requires higher utility without more spoiled decisions, false clears or missed policy cases. The count heuristic was a separate control. The frozen edit then missed all six empty-policy cases on the first test.

| Method | Correct | Reads | Fixed | Spoiled | False clears | Utility |
|---|---:|---:|---:|---:|---:|---:|
| Votes only | 30/48 | 0 | 0 | 0 | 9 | 30.0 |
| Qwen decides | 36/48 | 43 | 7 | 1 | 5 | 31.7 |
| Qwen with its own advice | 32/48 | 26 | 2 | 0 | 8 | 29.4 |
| Count heuristic + Qwen | 41/48 | 18 | 11 | 0 | 3 | 39.2 |
| Always + Qwen | 41/48 | 48 | 12 | 1 | 3 | 36.2 |

The edit reduced reads, yet false clears rose from 5 to 8 compared with the original model. A validation win was insufficient to ship it.

## 2. Separate choosing a tool from reading its result

After observing that failure I added an independent arithmetic reader and a stronger control. I reused the first development and validation data, with a new 96-ticket test generated only after selecting the second policy. This follow-up is exploratory. The first 48 cases should not be pooled with the second 96 as one blind test.

[Training](inquiry.py) compares the measured utility of reading and skipping on each development ticket. The label is the better action and its weight is the absolute utility gap. Batch gradient descent fits eight logistic coefficients for bias, three votes, clipped age and three clause-count buckets. Three checkpoints share the same training trajectory. The arithmetic reader checks empty, contradictory and expired limits. It never sees the target.

[Selection](transfer.py) starts from always reading with Qwen. The same non-regression gate compares all three checkpoints with Qwen and with arithmetic. It selects epoch 100 with arithmetic, scoring 24/24 with 18 reads on validation. The new test varies elapsed time independently of the base limit, permits three rules and randomizes existing objections. Rule eligibility requires finance and policy to be clear. The count control further requires the number of rows to differ from one.

| Method | Correct | Reads | Fixed | Spoiled | False clears | Utility |
|---|---:|---:|---:|---:|---:|---:|
| Votes only | 73/96 | 0 | 0 | 0 | 15 | 73.0 |
| Qwen decides | 83/96 | 91 | 11 | 1 | 10 | 73.9 |
| Qwen with its own advice | 80/96 | 70 | 7 | 0 | 11 | 73.0 |
| Count heuristic + Qwen | 85/96 | 25 | 12 | 0 | 9 | 82.5 |
| Always + Qwen | 87/96 | 96 | 15 | 1 | 7 | 77.4 |
| Eligible + Qwen | 87/96 | 48 | 15 | 1 | 7 | 82.2 |
| Learned + Qwen | 87/96 | 50 | 15 | 1 | 7 | 82.0 |
| Learned + calculation | 96/96 | 50 | 23 | 0 | 0 | 91.0 |
| Eligible + calculation | 96/96 | 48 | 23 | 0 | 0 | 91.2 |

The two learned rows use identical retrieval decisions. Their difference isolates the reader on this sample. The eligible calculation control has an inherent advantage because the labels use the same business definitions and finance and proof votes are simulated correctly. No claim is made about unstructured contracts, image verification, real customer data or continuous improvement of model weights.

## Reproduction

Use the isolated CUDA environment from [the previous study](LEAD.md). Run from the repository root.

```sh
python -m study.run_inquiry
python -m study.transfer
python -m unittest discover -s tests
```

Each GPU run writes its own root-level JSON. The follow-up defaults to the published first run in `web/inquiry.json`. CPU tests reconstruct the datasets, fit the small model, replay promotions, rescore individual routes and exercise the scoped local tool. The [local desk](../RUNBOOK.md) uses JSON responses from a local endpoint and always retains the business checks. Neither the experimental advice nor any learned checkpoint is automatically deployed. Human approval remains mandatory.
