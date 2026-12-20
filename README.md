# Return Ops

[**动态能力画像 / Expert profiles**](https://mryakbuilds.github.io/fieldnotes-ai/returns/profiles.html) · [实验、数据与复现](study/PROFILES.md)

主控何时应该换人，何时该让原来的专家重新接单？在 UCI Online Retail II 的 171,826 个商品周上，默认策略在高频组换人三次，有一次当周误差反而上升。总体 MAE 从 1.619 降到 1.603，区间估计仍包含零。另用 Qwen3-4B 完成 180 对正反序选人，18 对改变了选择。可调整周报延迟和换人门槛。

[**Agent 元认知 / When should an agent ask for help?**](https://mryakbuilds.github.io/fieldnotes-ai/returns/meta.html) · [论文、方法与复现](study/META.md)

用两批共 1,280 条 Amazon ESCI 公开记录检验商品匹配。第二轮测试里，Qwen3-4B 自评至少 90% 的 171 条初判中有 52 条错。默认价格下，主控对 320 条中的 64 条暂缓处理，其余 256 条错 47 条。去掉自评后，同样回答 256 条，少查 67 次，多错 1 条。把暂缓代价从 1 调到 2，观察它为什么改请专家复核 34 条。

[**选择性遗忘与知识冲突 / Selective forgetting**](https://mryakbuilds.github.io/fieldnotes-ai/returns/conflict.html) · [数据、代码和论文](study/CONFLICT.md)

两条记忆都指向下午三点，指定版本却是两点。我用 10 个 IANA 历史版本和 18 个时区核对了 197,280 个正午换算结果。在 120 个新测试项上，Qwen3-4B 精简提示查档 90 次，交换记忆顺序后查档 110 次。页面可以切换保留策略、断开档案和交换卡片。规则来自公开历史版本，问题是按版本差异构造的测试。

[**长期记忆与持续学习 / Real data replay**](https://mryakbuilds.github.io/fieldnotes-ai/returns/memory.html) · [数据来源、实验结果与论文](study/MEMORY.md)

旧策略在什么情况下会失效？我把售后规则版本管理的问题带到纽约市 TLC 的公开数据上，用 16,652,146 条行程记录回放两次收费变化。系统监测预测偏差，用次日数据验证候选模型，保留旧版供历史查询。Qwen 发起的两次复核与数值检测一致，但有一次把偏差方向说反了。交互页保留了原文。

[**主控查证与策略学习 / Evidence audit**](https://mryakbuilds.github.io/fieldnotes-ai/returns/inquiry.html) · [实验与论文](study/INQUIRY.md)

主控通过查证纠正了 N07 的漏判。自改建议通过验证后，在 48 张新工单上却从 36 张分对降到 32 张。第二轮将查询策略与期限核算分开，在另外 96 张模拟工单上做对照。用同一个学习策略查 50 次，14B 复核分对 87 张，程序核算分对 96 张。页面可以调整签收天数、投票和条款数，直接运行训练后的查询策略。

[**主控对照 / 4B、14B 与固定优先级**](https://mryakbuilds.github.io/fieldnotes-ai/returns/lead.html) · [实验设计和逐轮输出](study/LEAD.md)

N03 和 N07 的三票完全相同，正确去向却不同。固定专业角色的输出，在 Colab T4 上用 NF4 重跑，两个主控都从旧提示的 12/16 提升到均衡示例的 15/16，追平固定优先级。均衡示例由人工设计。模型自己提出的六版指令全部回滚。查看逐单分流、24 条格式测试和模型改写原文。

[**真实模型协作回放 / Qwen3 on Colab**](https://mryakbuilds.github.io/fieldnotes-ai/returns/team.html) · [Method, failures and run files](study/)

为什么三个角色都投了通过，工单仍应拦下？查看 9 张工单的真实模型建议、2 次纠错和 5 次提示词改版。第二套实验中，主控在 16 张新工单上只分对 5 张。我们保留了全部失败记录，没有把模型自动接到审批权限上。

**电商售后 / LangChain 条款检索 / LangGraph 复核**
[在线工单回放](https://mryakbuilds.github.io/fieldnotes-ai/returns/#desk) · [部署和操作手册](RUNBOOK.md) · [测试](tests/) · [项目时间线](https://mryakbuilds.github.io/fieldnotes-ai/learn/#recent)

一张订单实付 120 元。两笔申请分别为 76 元、68 元。两位同事各自打开工单时，系统都显示余额充足。如果两人同时点批准，会发生什么？

打开 [RT-108](https://mryakbuilds.github.io/fieldnotes-ai/returns/#desk)，切换到“处理后”。第一笔占用 76 元后，第二笔可用 44 元，超出 24 元。系统重新核对余额，拒绝第二笔预留。另一张工单 RT-102 展示凭证补交和再次审批。所有案例均为虚构，回放由代码生成。

## Three projects, one case history

| Project | Start here | Operational behavior |
| --- | --- | --- |
| [Returns ledger](ops/ledger.py) | [Reconcile a CSV batch](https://mryakbuilds.github.io/fieldnotes-ai/returns/#ledger) | Immutable order snapshots, all-or-nothing intake, duplicate replay, outstanding exposure and CSV export |
| [Policy search](ops/policy.py) | [Compare conflicting clauses](https://mryakbuilds.github.io/fieldnotes-ai/returns/#policy) | LangChain runnables filter by market, product category, reason and date, then rank Chinese bigrams and English words with BM25. A higher rank never discards a conflicting rule. |
| [Case desk](ops/desk.py) | [Inspect the handoff](https://mryakbuilds.github.io/fieldnotes-ai/returns/#desk) | LangGraph routes parallel checks, evidence requests and supervisor exceptions. A separate human role reserves funds locally. No payment connector. |

Built in December 2026 to revisit questions from e-commerce and my 2025 study of LangChain. The three modules share an install, a data contract and integration tests. The returns desk uses fictional fixtures. The separate memory study uses aggregate public taxi data.

## Run locally

Use Python 3.12 and uv from the repository root. Dependencies are pinned in [uv.lock](uv.lock). No provider account is required.

```sh
uv sync --locked
uv run python -m ops reconcile fixtures/orders.csv fixtures/claims.csv --shop DEMO --db sample.sqlite
uv run python -m ops search CN GEAR DAMAGE 2026-07-05 photo
uv run python -m ops demo
uv run python -m unittest discover -s tests -v
```

The first command after setup reports CNY 24.00 of exposure on OD-107. CSV amounts are integer minor units. The search returns two contradictory sources. The demo uses its own temporary database and prints both snapshots. To use the HTTP service with separate operator identities follow [the runbook](RUNBOOK.md).

```mermaid
flowchart LR
    Orders[Orders + claims] --> Ledger[(SQLite)]
    Ledger --> Finance[Balance role]
    Ledger --> Terms[Policy role]
    Terms --> Proof[Evidence role]
    Finance --> S[Supervisor]
    Proof --> S
    S -->|Exception| Ops[Analyst]
    Ops -->|Record evidence| Ledger
    S -->|Clear| R[Reviewer]
    R -->|Version + policy + available balance| Ledger
```

**Rules mode** runs offline, including the public replay. **Model mode** adds three role-specific reviews against a local model. Each may inspect one read-only observation before a final vote. Model failure, dissent or invalid output blocks automatic progression. The supervisor is deterministic. Only an authenticated reviewer can approve. See [tests for failure, veto, tool budgets and races](tests/test_ops.py).

## Evidence and boundaries

- 69 tests cover input validation, transaction rollback, effective dates, model failure, permissions, concurrent decisions, evidence, a loopback HTTP round trip, coordinator safeguards and integrity checks on recorded model runs. CI uses saved traces and injected responses. The separate GPU study used real inference.
- Local Python 3.12 benchmark on Windows, one process, five fictional rules, SQLite WAL. Importing 2,000 orders and 2,000 claims took 91.40 ms once. Median reconciliation was 28.43 ms over 10 runs. Median rule-mode case processing including storage was 22.67 ms across 100 cases, p95 29.92 ms. Run `uv run python -m ops.benchmark --size 2000`. These measurements exclude network and inference.
- **Deployment target** is a single-host internal pilot. The desk does not send money, verify image contents, reconcile a live payment processor or use a shared identity provider. Production needs a merchant-specific policy review, external reconciliation, operational controls and representative load tests. See [operating limits](RUNBOOK.md#operating-limits).
