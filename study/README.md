# When three specialists agree and still fail

[Interactive replay / 查看复盘](https://mryakbuilds.github.io/fieldnotes-ai/returns/team.html) · [Operator desk](../ops/desk.py) · [Offline checks](../tests/test_study.py)

**2026-12-19 · Google Colab · Tesla T4 · Qwen3-4B-Instruct-2507**

一张工单缺少破损照片，另一张超过了七天申请期限。模型在三个角色上都投了通过票。原系统拦下两单，模型看到错误反馈后改判。但仔细读 RT-106 的复盘，模型把签收后的天数理解成了用户年龄。改判正确，解释仍然错误。

## What ran

One frozen model serves different roles with separate inputs. The graph sends three specialist messages to a coordinator. GPU calls share one lock. The coordinator sees votes, never the original evidence. A separate editing call writes a short error report and a candidate instruction. No model weight update or autonomous code change occurs. Public pages replay the saved outputs without calling a provider.

- [Nine original cases](../web/bridge.json) ran through the actual SQLite-backed Desk with [a model adapter](bridge.py). The model made 28 decisions, including one extra lookup. This path keeps the deterministic supervisor and human approval. No funds were reserved by this study.
- [Two rechecks](../web/retry.json) revisit RT-102 and RT-106 after explicit feedback. Each switched from clear to escalation. The retry is an in-sample diagnostic. Neither instruction was deployed.
- [Study I](../web/team-run.json) tests a model coordinator with no hard rules in its decision path. The editor changes one role at a time and can request a helper. All three revisions tied the original 3/12 on the selection set and rolled back. One candidate even added a prior credit to the balance. The unchanged model scored 1/12 on the first holdout.
- [Study II](../web/repair.json) is a follow-up designed after observing the first failure. It reuses the 12 training cases and 12 selection cases. We added read-only arithmetic and calendar helpers, explicit handoffs and a second round with labeled examples. The model generated the feedback and revised instructions. Round one tied and rolled back. Round two improved selection from 3/12 to 6/12 with no increase in false clears. Only after selection did we evaluate a new 16-case test set.

## Results on the fresh 16

| Decision | Original | Selected |
| --- | ---: | ---: |
| Finance | 10 | 16 |
| Terms | 5 | 15 |
| Evidence | 15 | 16 |
| Model coordinator | 4 | 5 |
| Fixed priority using the same specialist votes, post-hoc | 6 | 15 |

The two protocols have different holdouts. Compare versions within a study. The model coordinator never selected human approval on either arm of the fresh holdout, missing all four eligible cases. Five routes improved and four regressed. Open N02 for a regression. All specialists got the case right, but the lead sent it to policy instead of finance. The fixed priority comparison uses the known task specification after the run. It is a diagnostic, not an independently validated deployment result. N07 still fails under this comparison.

### Protocol and data

All records are authored examples. See [initial cases](cases.py) and [new cases](repair.py). A clear route means human approval review only. Otherwise route to finance, then policy, then evidence in that order. The editor learns from fit errors. The gate keeps a candidate only on strict improvement without additional false clears. Correcting a training mistake by itself earns no promotion. The two studies change several variables together. This run cannot attribute gains solely to prompting, or show the model improved on unseen merchant data.

Decisions select the highest first-token logit among permitted letter tokens. This constrained classifier does not generate a long answer before voting. Feedback and updated instructions use greedy free-text generation. The JSON files contain inputs, votes, role feedback, scores and lineage. A model statement is a proposal to inspect, not a verified fact.

### Reproduce

From the project root on a fresh CUDA machine with PyTorch, for example a Colab T4, install the dependencies and run the following commands. The experiment downloads the public checkpoint pinned in [bootstrap.py](bootstrap.py). It needs no Drive mount, private dataset or provider key.

```sh
python -m pip install transformers==4.57.6 "accelerate>=1,<2" "langgraph>=1,<2" "langchain-core>=1,<2" httpx
python -m study.run
```

The original kernel used PyTorch 2.14.1+cu130. This entrypoint groups the stages originally run in separate notebook cells. Output files are written to the project root. Existing published examples in web/ are left untouched. GPU, library and batch differences can change individual choices. Review any new outputs before sharing.

To verify the stored records without a GPU run `uv run python -m unittest discover -s tests`. The tests recompute selection, role scores, routing, tool calls and the two intercepted cases.
