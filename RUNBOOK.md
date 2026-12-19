# Local operator guide

## Prepare data

Use a dedicated directory with access limited to the pilot team. Never put credentials or real shop exports in Git. Test with the checked-in fictional records first.

| Input | Contract |
| --- | --- |
| [Orders](fixtures/orders.csv) | One settlement snapshot per order per shop. CNY, EUR or USD. Paid and previously credited amounts in integer minor units. Delivered date YYYY-MM-DD. |
| [Claims](fixtures/claims.csv) | One ID per claim. Reference a known order. Amount must be positive. Receipt and photo flags are exactly true or false. They record an operator attestation, not a file upload. |
| [Policy book](fixtures/policies.json) | Unique ref, exact market, category and reason, start inclusive and end exclusive. The filing date selects the policy. The delivery day is day zero. The days limit is inclusive. |

Identifiers use uppercase ASCII letters, digits, hyphens and underscores. One batch accepts up to 5,000 orders and 5,000 claims. Use stable opaque identifiers. Do not include names, addresses, private notes or customer contact data. A duplicate identifier with different content rejects the whole batch. Corrections to immutable order snapshots require a reconciled replacement dataset. Never count reserved money again as a prior credit.

## Start a pilot

Install with `uv sync --locked`. On the service machine create a private working directory named `var`, excluded by Git. The initialization command refuses to overwrite an existing file.

```sh
mkdir var
uv run python -m ops init-users var/users.private.json
uv run python -m ops serve --users var/users.private.json --db var/pilot.sqlite --policies fixtures/policies.json
```

The service listens on 127.0.0.1 port 8765. The operator file assigns separate random tokens to an analyst, reviewer and read-only user in shop DEMO. Restrict file permissions, especially on Windows. Provide only the appropriate token to each operator using a private channel. Replacing tokens or policies requires a process restart. The CLI prompts without echo. Use one command per review step. A real deployment should use managed identity and independent users on a trusted network.

### Analyst

```sh
uv run python -m ops.client import fixtures/orders.csv fixtures/claims.csv
uv run python -m ops.client queue
uv run python -m ops.client analyze RT-102 0
uv run python -m ops.client evidence RT-102 1 photo
uv run python -m ops.client analyze RT-102 2
```

The first review finds a missing photo. Record a supplement only after inspecting the evidence in your source system. The prior report and the supplemental flag remain in the event history. After reanalysis the version is 3.

### Reviewer

```sh
uv run python -m ops.client get RT-102
uv run python -m ops.client approve RT-102 3
uv run python -m ops.client export
```

Expect approved, version 4 and a reservation of 14900 minor units. Approval never pays money. Use `reject CASE VERSION invalid_request` or `reject CASE VERSION customer_withdrew` for a reviewed rejection. Closed cases cannot be reopened. Use the current version shown by get, never automatically retry a decision.

## HTTP interface

The machine-readable schema is at /openapi.json. All business requests need a bearer token and inherit its shop. No caller-supplied shop or actor field is accepted.

| Method and path | Role | Input |
| --- | --- | --- |
| GET /health | Local | Liveness and configured mode only |
| POST /v1/batches | Analyst | orders and claims arrays with JSON integers and booleans |
| GET /v1/reconciliation.csv | All operators | Snapshot with credited, reserved, pending, available and exposure |
| POST /v1/policies/search | All operators | market, category, filed, reason, optional question |
| GET /v1/cases | All operators | Optional state, limit 1–500, after last case ID |
| GET /v1/cases/{cid} | All operators | Case, last report and event history |
| POST /v1/cases/{cid}/analyze?version=0 | Analyst | Expected version |
| POST /v1/cases/{cid}/evidence | Analyst | version, kind |
| POST /v1/cases/{cid}/decision | Reviewer | version, decision, reason |

A 409 indicates a changed version, closed case, invalid transition, insufficient balance, changed policy or conflicting intake. Read the case and reconcile before acting. A 422 indicates a schema error. A 404 also covers cases outside the operator's shop. After any timeout read the current case first. A pending claim does not reserve funds. The final reservation uses a SQLite immediate write transaction and rechecks policy and balance.

## Optional model review

With a local Ollama-compatible server at 127.0.0.1 port 11434, append `--model LOCAL_MODEL_NAME` to the serve command using an installed model that accepts JSON schemas. Each role receives structured facts and can request its own observation once. Balance can inspect prior reservations, terms can inspect up to eight applicable intervals and evidence can inspect proof flags. The model cannot choose arbitrary tools or approve a claim. The client uses a 15-second HTTP phase timeout, skips system proxies and sends no attachments. Use only synthetic cases until local model behavior is evaluated. The public demo and CI require no model.

## Operating limits

- One process and one local disk. Use a separate instance for each distinct policy book. All shops in an instance share the same rules. Avoid network drives. The event table rejects normal update and delete, but database administrators can alter the file.
- Use SQLite's backup API for a consistent live copy, or stop the process and preserve the database and its WAL together. Restore to a separate path, run integrity checks and compare reserved totals and event counts before switching. Keep a protected copy of the exact policy version used.
- Pilot only. Before wider deployment add SSO, TLS termination, request limits, monitoring, independent audit storage, backup drills, retention rules, escalation SLAs and a reconciliation adapter for order revisions and external refunds. Scope the commercial rules with the merchant. The example terms are fictional.
- The public web directory contains only a read-only fictional replay generated with `uv run python -m ops.replay`. It uses the parent portfolio's avatar. Never replace it with a live export.

### Optional local coordinator

Append `--model SPECIALIST_MODEL --lead-model COORDINATOR_MODEL` to the same serve command. Both models must be available on the local endpoint. The initial routing proposal sees only three named clear/block flags. Its JSON suggestion, the priority result and their agreement are stored in `report.coordination`. The final assignment is `report.owner`. A business exception always takes precedence. If only model objections remain, route them to finance, policy or support in that order. With three clear votes, a lead error or disagreement sends the ticket to a supervisor. Missing specialist votes bypass the lead. No path authorizes payment.

Use [the offline study](study/LEAD.md) to review edits. No prompt is installed automatically. The local JSON interface and serving engine differ from the restricted one-token Colab test. Validate them separately before any pilot.

### Read-only policy checks

When the initial priority is human review or proof collection, the local coordinator can request one policy lookup. Only the three flags, elapsed days and match count are offered first. On a read, the server binds market, category, reason and date to the current claim. It returns at most eight applicable records with reference, effective dates, day limit and required evidence. No free-text policy bodies, attachments or customer identifiers go to the lead. A missing or invalid response, repeated lookup, excess row count, snapshot mismatch or flag triggers a policy exception. The model cannot clear an existing block.

Inspect `report.coordination.inquiry` for the requested action, read count, references, model finding, independent arithmetic check and result. The field is absent when the inquiry is bypassed. Expect up to two extra local model calls. Existing business checks still run on every claim. The [offline learning study](study/INQUIRY.md) uses an independent synthetic benchmark. Its learned weights are never installed on the desk by a study run.
