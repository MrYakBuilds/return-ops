"""Console client for a single local operator. No key on the command line."""

import argparse
import getpass
import json

import httpx

from .ledger import from_files


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="action", required=True)
    queue = sub.add_parser("queue")
    queue.add_argument("--after", default="")
    sub.add_parser("export")
    batch = sub.add_parser("import")
    batch.add_argument("orders")
    batch.add_argument("claims")
    for verb in ["get", "analyze", "evidence", "approve", "reject"]:
        entry = sub.add_parser(verb)
        entry.add_argument("cid")
        if verb != "get":
            entry.add_argument("version", type=int)
        if verb == "evidence":
            entry.add_argument("kind", choices=["receipt", "photo"])
        if verb == "reject":
            entry.add_argument("reason", choices=["invalid_request", "customer_withdrew"])
    a = p.parse_args()
    token = getpass.getpass("Local operator token: ")
    with httpx.Client(
        base_url="http://127.0.0.1:8765/v1/",
        trust_env=False,
        headers={"Authorization": "Bearer " + token},
        timeout=130,
    ) as api:
        if a.action == "queue":
            r = api.get("cases", params={"after": a.after})
        elif a.action == "export":
            r = api.get("reconciliation.csv")
        elif a.action == "import":
            r = api.post("batches", json=from_files(a.orders, a.claims).model_dump(mode="json"))
        else:
            from pydantic import TypeAdapter

            from .ledger import Code

            url = "cases/" + TypeAdapter(Code).validate_python(a.cid)
            if a.action == "get":
                r = api.get(url)
            elif a.action == "analyze":
                r = api.post(url + "/analyze", params={"version": a.version})
            elif a.action == "evidence":
                r = api.post(url + "/evidence", json={"version": a.version, "kind": a.kind})
            else:
                r = api.post(
                    url + "/decision",
                    json={
                        "decision": "approved" if a.action == "approve" else "rejected",
                        "reason": getattr(a, "reason", "verified"),
                        "version": a.version,
                    },
                )
        if not r.is_success:
            raise SystemExit(f"HTTP {r.status_code}: " + r.text)
        print(r.text if a.action == "export" else json.dumps(r.json(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
