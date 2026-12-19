import argparse
import json
import os
import tempfile
from pathlib import Path

from pydantic import ValidationError

from .desk import Desk, Review, Supplement, local_model
from .ledger import as_csv, from_files, ingest, initialize, reconcile
from .policy import Book, Query


def demo():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sample.sqlite"
        initialize(path)
        batch = from_files("fixtures/orders.csv", "fixtures/claims.csv")
        ingest(path, "DEMO", "IMPORT", batch)
        desk = Desk(path, Book.read("fixtures/policies.json"))
        for claim in batch.claims:
            desk.analyze("DEMO", claim.case_id, "OPS", 0)
        cases = [desk.get("DEMO", c.case_id) for c in batch.claims]
        snapshot = reconcile(path, "DEMO")
        desk.supplement("DEMO", "RT-102", "OPS", Supplement(version=1, kind="photo"))
        desk.analyze("DEMO", "RT-102", "OPS", 2)
        for cid, v in (("RT-102", 3), ("RT-107", 1)):
            desk.decide("DEMO", cid, "LEAD", Review(version=v, decision="approved", reason="verified"))
        desk.analyze("DEMO", "RT-108", "OPS", 1)
        return {
            "initial": cases,
            "ledger": snapshot,
            "final": [desk.get("DEMO", c.case_id) for c in batch.claims],
            "updated": reconcile(path, "DEMO"),
        }


def main():
    cli = argparse.ArgumentParser(description="Local merchant returns desk")
    sub = cli.add_subparsers(dest="action", required=True)
    sub.add_parser("demo")
    search = sub.add_parser("search")
    for key in ("market", "category", "reason", "filed", "question"):
        search.add_argument(key)
    search.add_argument("--policies", default="fixtures/policies.json")
    audit = sub.add_parser("reconcile")
    audit.add_argument("orders")
    audit.add_argument("claims")
    audit.add_argument("--db", required=True)
    audit.add_argument("--shop", required=True)
    serve = sub.add_parser("serve")
    for key in ("db", "users", "policies"):
        serve.add_argument("--" + key, required=True)
    serve.add_argument("--model")
    serve.add_argument("--lead-model", help="optional local coordinator with checked routing")
    sub.add_parser("init-users").add_argument("path")
    args = cli.parse_args()
    if args.action == "demo":
        result = demo()
    elif args.action == "init-users":
        import secrets

        accounts = [
            dict(name=r.upper(), shop="DEMO", role=r, token=secrets.token_hex(32))
            for r in ("analyst", "reviewer", "reader")
        ]
        with os.fdopen(os.open(args.path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as f:
            json.dump(accounts, f, indent=2)
        return
    elif args.action == "search":
        result = Book.read(args.policies).ask(
            Query(**{k: v for k, v in vars(args).items() if k in Query.model_fields})
        )
    elif args.action == "reconcile":
        from pydantic import TypeAdapter

        from .ledger import Code

        shop = TypeAdapter(Code).validate_python(args.shop)
        initialize(args.db)
        ingest(args.db, shop, "IMPORT", from_files(args.orders, args.claims))
        print(as_csv(reconcile(args.db, shop)), end="")
        return
    else:
        import uvicorn

        from .api import create_app

        try:
            users = json.loads(Path(args.users).read_text(encoding="utf-8"))
            if args.lead_model and not args.model:
                cli.error("--lead-model requires --model")
            app = create_app(
                args.db,
                Book.read(args.policies),
                users,
                local_model(args.model, args.lead_model) if args.model else None,
            )
        except ValueError:
            cli.error("Invalid users or policy configuration")
        uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False, limit_concurrency=32)
        return
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    from .ledger import Conflict

    try:
        main()
    except (Conflict, ValidationError, ValueError):
        raise SystemExit("Invalid or conflicting data. Check the schema and identifiers.") from None
