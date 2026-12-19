# 规则变了，旧账怎么算？

[按日交互回放](https://mryakbuilds.github.io/fieldnotes-ai/returns/memory.html) · [Colab 输出](../web/memory.json) · [反馈延迟测试](../web/delays.json) · [SQLite 版本库](vault.py)

**研究问题**　旧策略何时失效？让主控只看连续两天的预测偏差，观察它能否发起复核。再比较四种更新方法，检查学习新模式后能否复查旧行程。

**实际结论**　2025 年的拥堵区费用实验里，直接覆盖模型后，用最新参数回算旧行程，准确率从 99.80% 降到 32.28%。保留旧版，按行程日期和系统获知日期检索后，旧行程恢复到 99.80%，新行程为 85.49%。这是保留历史版本的效果。Qwen 的权重全程冻结，实验无法证明神经网络内部解决了灾难性遗忘。

## Real data and task

Six [NYC TLC Yellow Taxi monthly files](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) contain 20,917,058 rows before filtering. The two main streams include **16,652,146** usable trip records. The control reuses the 2025 files and is excluded from that total. The [data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) distinguishes the CBD charge from the separate New York State congestion surcharge. TLC cautions that providers submit these records and accuracy is not guaranteed.

| Stream | Files | Label from recorded data | Trips |
|---|---|---|---:|
| Meter | Nov 2022 – Jan 2023 | Improvement surcharge rounds to $1 | 8,584,164 |
| Zone | Jan – Mar 2025 | CBD congestion fee is positive | 8,067,982 |
| Control | Jan – Mar 2025 | Improvement surcharge rounds to $1 | 8,048,992 |

[Data preparation](tlc.py) keeps pickups within the file month, standard rate code 1, credit card or cash payments, pickup zone 1–263 and nonnegative, nonmissing values for the target field. File hashes and counts are in the JSON. The collector aggregates within Colab by pickup date and zone. Only aggregate counts, forecasts, fitted parameters and model responses leave the runtime. The analysis predicts recorded binary flags. It does not determine fare compliance, infer the route taken or compute a bill.

The [2022 industry notice](https://www.nyc.gov/assets/tlc/downloads/pdf/industry-notices/industry_notice_22_02_english.pdf) gives December 19 as the start and notes the meter calibration condition. The [2025 dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) gives January 5 for the CBD charge. Some January 4 pickups have a positive entry. We keep them. The cause was not established.

## What the agent actually did

1. **Predict.** Fit the first two days. Each pickup zone gets a smoothed positive rate, with 20 pseudo-observations at the pooled rate. Unseen zones use the pooled rate. No fee fields enter the predictor. The score for a day uses the model available before its labels are examined.
2. **Detect.** Days three and four are reserved for retrospective tests. Beginning on day five, calculate observed minus predicted daily share in percentage points. Qwen3-4B-Instruct-2507 on a Colab Tesla T4 sees only two signed gaps and an explicit 20-point review policy. Its restricted actions are monitor, request evaluation and wait. A parallel numerical check also requests evaluation for two same-direction gaps of at least 20 points. Both can initiate training. The detector is hand designed.
3. **Learn and verify.** Learn candidate zone probabilities from the two flagged days. Score them against the live version on the following day. Accept only if mean squared probability error (Brier score) falls by at least 0.002. The last 28 days are held out and no training or alerts occur there. The short Qwen notes are logged after selection and have no authority.
4. **Remember.** Store the first flagged day as the inferred start, and the day after verification as the earliest simulated availability. A lookup must satisfy both timestamps. The [CPU audit](audit_memory.py) restores snapshots from SQLite after closing the connection and rescores every day from day five. An operational system should verify the effective date against authoritative records before changing business rules.

| Stream | First flagged day | Review request | Validation Brier, live → candidate | Available from |
|---|---|---|---|---|
| Meter | Dec 19, 2022 | Dec 20 | 0.99315 → 0.00844 | Dec 22 |
| Zone | Jan 5, 2025 | Jan 6 | 0.70769 → 0.10229 | Jan 8 |
| Control | — | — | — | Initial only |

Qwen requested exactly the same two reviews as the numerical guard in 166 decisions. No incremental detection benefit was demonstrated. Its first note even reversed the direction of the positive gaps. Both notes suggested reducing complexity without experimental evidence. The replay shows the original text with a warning.

## Retention and adaptation

Accuracy thresholds probabilities at 0.5. Each record has equal weight. Old and new scores are evaluated after the replay on different holdouts. Replay pools the original two training days and the latest accepted two-day batch, weighted by trip volume. The overwrite baseline replaces all previous parameters. The versioned policy keeps both snapshots and routes by date.

| Memory | Meter old | Meter new | Zone old | Zone new |
|---|---:|---:|---:|---:|
| Freeze initial | 99.9987% | 0.17% | 99.80% | 22.62% |
| Overwrite | 0.0013% | 99.83% | 32.28% | 85.49% |
| Pooled replay | 99.66% | 0.57% | 99.80% | 22.62% |
| Dated snapshots | 99.9987% | 99.83% | 99.80% | 85.49% |

These extreme meter scores largely reflect the base-rate reversal. The effective task identifier is available at lookup time, and restoring unchanged weights preserves their old score by construction. Pooling without a time feature is a weak comparator when labels change. This benchmark measures routing across regimes, not general reasoning ability. The two transitions were selected using known events and the aggregate rates were inspected during design. Dates were withheld from the monitor. On the 2025 stream day five coincides with the change. A post-hoc check starting on day three with thresholds of 10, 20, 30 and 50 points yields the same first request dates and no control alarm. Evidence from two large abrupt shifts cannot establish sensitivity to small, gradual or recurring changes.

### Feedback delay

TLC releases files monthly with a publication lag. The daily experiment is retrospective. Holding the seed fixed and delaying new snapshot availability by 0, 7, 30 or 60 days gives zone accuracy of **84.24%, 79.45%, 63.24%, 41.46%** across all 7,770,610 trips from day five onward. These hypothetical delays are a stress test on recorded trips. They are not historical publication dates, a live SLA or the final 28-day test score.

## Research influences

- [Bifet and Gavaldà, Learning from Time-Changing Data with Adaptive Windowing](https://doi.org/10.1137/1.9781611972771.42) motivates monitoring online prediction quality. This implementation uses a fixed two-day threshold, with no ADWIN guarantees.
- [Experience Replay for Continual Learning](https://arxiv.org/abs/1811.11682) motivates revisiting old data. Here the simple pooled baseline uses sufficient statistics.
- [Overcoming catastrophic forgetting in neural networks](https://arxiv.org/abs/1612.00796) motivates testing earlier tasks after adaptation. This is a system memory experiment without EWC or neural fine-tuning.
- [LongMemEval](https://arxiv.org/abs/2410.10813) motivates testing information updates and time-aware retrieval separately. No benchmark scores are claimed.

## Reproduce

Use an isolated CUDA environment with PyTorch, transformers 4.57.6, accelerate, pandas, pyarrow and requests. From the project root run the following. The GPU and data scripts write to the repository root so they do not overwrite the public run.

```sh
python -m study.tlc
python -m study.run_memory
python -m study.audit_memory
```

For a CPU check of the published run, generate counts, copy the saved web/memory.json to a fresh root-level memory.json and run the audit. If source files change, compare hashes before interpreting the difference. The [recorded outputs](../web/memory.json) preserve the original numerical and language model decisions.

Use standard Python to restore the published versions in a new local file. The two lookups for the same trip return different versions.

```sh
python -m study.vault versions.sqlite --restore
python -m study.vault versions.sqlite --lookup zone 2025-01-05 2025-01-05
python -m study.vault versions.sqlite --lookup zone 2025-01-05 2025-01-08
```

The public site replays aggregate results. The research database is separate from the operational returns desk and cannot change its approval rules.
