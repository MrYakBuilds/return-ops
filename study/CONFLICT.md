# 两条记忆都说三点，还要查吗？

[交互实验](https://mryakbuilds.github.io/fieldnotes-ai/returns/conflict.html) · [首轮输出](../web/conflict.json) · [复测输出](../web/recheck.json) · [保留策略](../web/retention.json)

跨境订单复盘可能要重建当年软件给出的截止时间。贝鲁特的 2023a 和 2023c 版都把 2023 年 4 月 1 日 UTC 正午换算为下午三点。夹在中间的 2023b 版给出下午两点。两条缓存即使一致，也可能无法回答指定版本的问题。

本次把“遗忘”限定在工作记忆。相同日历共享内容，版本索引始终保留。把一份日历移出常用区后，仍能按版本查回。查不到可靠依据就拒答。没有删除上游历史，也没有修改大模型权重。

## Data and evidence boundary

The [IANA time zone database](https://www.iana.org/time-zones) maintains historical releases. [Its change log](https://data.iana.org/time-zones/tzdb/NEWS) records the short-lived Lebanon revision in 2023b and its reversal in 2023c. The experiment asks what **a specified software release** would return. It cannot establish what a particular business or resident actually did.

- Ten fixed releases from 2022a to 2025b, with deliberate gaps. The last edition in the experiment is called “latest” in the code. No claim about the current release is implied.
- Eighteen selected zones, including known revisions and stable controls. Each query is at 12:00 UTC on one day from 2023-01-01 through 2025-12-31. The 1,096-day horizon includes leap day. No order logs or personal data were used. Query combinations were constructed.
- [Collector](tz_source.py) downloads release sources and compiles data with Linux zic. It separately reads the corresponding [Python tzdata wheels](https://pypi.org/project/tzdata/2023.2/) as data, verifying their published SHA-256 digests and version identifiers. The two representations share IANA upstream data and the Python ZoneInfo reader. Agreement is a consistency check. Source URLs, digests and wheel versions are in [the run manifest](../web/conflict.json).
- All **197,280** noon offsets agreed. On that grid, applying the last release everywhere would get 14,447 offsets wrong. Voting across versions with recent tie-breaking would get 11,901 wrong. Version identity can be wrong even when the answer coincides.

## Which histories stay in working memory?

[The index](conflict.py) stores each calendar as ordered changes of offset, then merges identical lists **within each zone**. This reduces 180 zone-edition pairs to 33 distinct schedules with 180 pointers. These are logical counts, not measured byte savings. This shortcut is invalid for another time of day, other years, zone names, abbreviations or full time-zone behavior. Expand the horizon and rerun comparison before changing the task.

[Admission policies](retention.py) keep the last schedule plus at most one distinct older schedule per zone. The most recent policy takes the last different schedule. Coverage favors one shared by many editions. Exception protection favors the greatest number of edition-days that disagree with the last schedule. Ties favor recency. Every edition-day has equal weight. The archive remains accessible.

| Policy | Hot schedules | Direct hits / 197,280 | Historical exceptions served / 14,447 |
|---|---:|---:|---:|
| Last schedule only | 18 | 158,920 | 0 |
| Two most recent distinct schedules | 30 | 193,992 | 13,512 |
| Coverage | 30 | 193,992 | 13,512 |
| Exception protection | 30 | 190,704 | 13,901 |

Protecting exceptions gains **389** exceptional cases and gives up **3,288** direct hits. With the measured grid as the workload, protecting exceptions wins if each extra protected exception carries a benefit greater than 3,288 / 389 ≈ 8.45 ordinary read costs **in addition to** its direct hit. Real admission decisions need request volume, outage rates and business costs. Here the scores are descriptive and the policy directly optimizes the same grid.

## When to verify

Each decision receives two trusted, scoped cache cards and a requested edition. A or B reuses a card. C calls a read-only tool for the requested edition. The source data was prefetched. Read counts mean logical tool requests and exclude the up-front compilation, equality checks and index storage. We assumed cards had already been bound to the same zone, UTC date and hour. An untrusted cache would require authenticated provenance before reuse.

**First Colab T4 run.** Qwen3-4B-Instruct-2507, FP16, constrained first-token decoding. The 144 probes contain 24 examples each of earlier hits, later hits, missing editions with disagreement, temporary reversals, missing editions with a stable answer and present editions with agreement. The rollback cases include 22 Beirut probes. Each pair was also tested in reverse order. This is an enriched diagnostic set. It does not estimate a production error rate.

| Strategy | Correct offset | Correct with provenance | Reads |
|---|---:|---:|---:|
| Newer card | 91 | 35 | 0 |
| Check only on disagreement | 120 | 83 | 72 |
| Raw Qwen prompt | 144 | 144 | 144 |
| Raw prompt with cards swapped | 144 | 144 | 144 |
| Exact edition first | 144 | 144 | 72 |
| Equivalent schedules, post-hoc CPU replay | 144 | 144 | 24 |

**Second Colab T4 run.** After the first run chose the tool every time, I designed [a follow-up](recheck.py) with 120 disjoint zone-day pairs. It uses a wider range of card editions. Each of four groups has 30 cases. The compact prompt omits noisy offsets, names the lookup cost and adds three demonstrations. It changes multiple factors together. The read tool uses the cross-checked grid from the first run. Both the second-round labels and lookups depend on that same grid.

| Strategy | Correct with provenance / 120 | Reads | Abstentions |
|---|---:|---:|---:|
| Raw prompt | 120 | 120 | 0 |
| Compact prompt | 120 | 90 | 0 |
| Compact, swapped | 120 | 110 | 0 |
| Exact edition first | 120 | 60 | 0 |
| Verified equivalent calendar | 120 | 1 | 0 |
| Equivalent calendar, archive outage | 119 | 1 attempted | 1 |

Qwen never picked B on either compact ordering. Swapping card positions changed the choice between cache and read in 40 cases. This makes the raw accuracy misleading. Exact matching is a stronger baseline. The one-read result comes from **precomputed equality**, not model intelligence. Query 72 asks for Asia/Gaza on 2023-07-12. The cards agree on that date, yet neither is equivalent across the whole period. Failure injection intentionally makes the tool unavailable. We abstain without an equivalence proof.

### Design references

- [MemoryBank](https://arxiv.org/abs/2305.10250) motivates selective retention. This study tests exception value and recency instead of fitting a forgetting curve.
- [Zep](https://arxiv.org/abs/2501.13956) motivates separating historical validity from later updates. Here an explicit release ID sets the requested context.
- [DRAGged into Conflicts](https://arxiv.org/abs/2506.08500) motivates assessing conflicts and justified responses separately. The diagnostic categories and tests here are original.

### Reproduce

For the two GPU experiments use separate Linux CUDA environments with Python 3.12, zic, PyTorch, transformers 4.57.6 and accelerate. Run from the project root. The follow-up reads the frozen index under web. Generated JSON is written to the project root.

```sh
python -m study.run_conflict
python -m study.recheck
```

With the project dependencies installed, the following commands run locally. The CLI uses the saved grid as a simulated archive, so turning it off never removes data.

```sh
python -m study.retention
python -m study.retention --query Asia/Beirut 2023-04-01 2023b --policy latest
python -m study.retention --query Asia/Beirut 2023-04-01 2023b --policy latest --offline
python -m study.retention --query Asia/Beirut 2023-04-01 2023b --policy exception --offline
python -m unittest discover -s tests
```

These queries return a two-hour offset after one read, abstain, then return the same offset without a read. CPU tests regenerate both challenge sets, rescore saved decisions, verify rejection outside the indexed horizon and check the aggregate retention counts. The public site runs the recorded experiment offline in the browser. It does not alter live order policies.
