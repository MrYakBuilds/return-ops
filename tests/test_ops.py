import secrets
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError

from ops.__main__ import demo
from ops.api import create_app
from ops.desk import Desk, Review, Supplement
from ops.ledger import Batch, Conflict, Order, from_files, ingest, initialize, reconcile, tx
from ops.policy import Book, Query


def payload():
    return from_files("fixtures/orders.csv", "fixtures/claims.csv")


approve = Review(decision="approved", version=1, reason="verified")


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "test.db"
        initialize(self.path)
        self.book = Book.read("fixtures/policies.json")
        self.desk = Desk(self.path, self.book)
        self.batch = payload()
        ingest(self.path, "A", "INGEST", self.batch)


class Ledger(Base):
    def test_export(self):
        from ops.ledger import as_csv

        text = as_csv(reconcile(self.path, "A"))
        self.assertEqual(len(text.splitlines()), 9)
        self.assertNotIn("\r", text)

    def test_replay(self):
        self.assertEqual(ingest(self.path, "A", "USER", self.batch)["unchanged"], 17)
        self.assertEqual(len(self.desk.get("A", "RT-101")["events"]), 1)

    def test_invalid_amount(self):
        order = self.batch.orders[0].model_dump()
        for value in (True, 1.25, -1, 0, "500"):
            with self.assertRaises(ValidationError):
                Order(**{**order, "paid": value})

    def test_rollback(self):
        fresh = self.batch.orders[0].model_copy(update={"order_id": "NEW"})
        duplicate = self.batch.claims[0].model_copy(update={"amount": 1})
        with self.assertRaises(Conflict):
            ingest(self.path, "A", "USER", Batch(orders=[fresh], claims=[duplicate]))
        self.assertEqual(len(reconcile(self.path, "A")), 8)

    def test_missing_order_and_before_delivery(self):
        for value in [
            {"order_id": "UNKNOWN"},
            {"filed": self.batch.orders[-1].delivered, "order_id": "OD-108"},
        ]:
            if value["order_id"] == "OD-108":
                value["filed"] = self.batch.orders[0].delivered
            with self.assertRaises(Conflict):
                ingest(
                    self.path,
                    "A",
                    "USER",
                    Batch(
                        orders=[],
                        claims=[self.batch.claims[0].model_copy(update={"case_id": "NEW", **value})],
                    ),
                )

    def test_aggregate(self):
        rows = reconcile(self.path, "A")
        self.assertEqual(rows[0]["exposure"], 1600)
        self.assertEqual(rows[6]["exposure"], 2400)
        self.assertEqual(rows[4]["currency"], "EUR")

    def test_append_only(self):
        with self.assertRaises(sqlite3.IntegrityError), tx(self.path, True) as db:
            db.execute("DELETE FROM events")


class Retrieval(Base):
    def ask(self, day, category="HOME", market="CN"):
        return self.book.ask(
            Query(market=market, category=category, reason="DAMAGE", question="破损 照片", filed=day)
        )

    def test_effective_boundary(self):
        self.assertEqual(self.ask("2026-06-30")["days"], 7)
        self.assertEqual(self.ask("2026-07-01")["days"], 14)

    def test_no_market_fallback(self):
        self.assertEqual(self.ask("2026-07-30", market="EU")["status"], "missing")

    def test_conflict_even_if_query_favors_one(self):
        result = self.ask("2026-07-30", "GEAR")
        self.assertEqual(result["status"], "conflict")
        self.assertEqual([x["ref"] for x in result["citations"]], ["CN-G2", "CN-G1"])
        self.assertIsNone(result["days"])

    def test_duplicate_refs(self):
        with self.assertRaises(ValueError):
            Book(self.book.rules * 2)


class Workflow(Base):
    def test_bounded_tools(self):
        seen = []

        def request(role, facts):
            seen.append(role)
            if "observation" in facts:
                return {"action": "pass", "basis": "clear"}
            return {"action": "inspect", "basis": "incomplete"}

        d = Desk(self.path, self.book, request)
        report = d.analyze("A", "RT-103", "OPS", 0)["report"]
        self.assertEqual(len(seen), 6)
        self.assertEqual(report["queue"], "review")
        self.assertEqual(report["proof"]["inspected"], "evidence_flags")

    def test_tool_budget(self):
        d = Desk(self.path, self.book, lambda *args: {"action": "inspect", "basis": "incomplete"})
        self.assertEqual(d.analyze("A", "RT-103", "OPS", 0)["state"], "exceptions")

    def test_replay(self):
        data = demo()
        self.assertEqual([x["state"] for x in data["initial"]].count("review"), 4)
        self.assertEqual(data["final"][7]["report"]["finance"]["shortfall"], 2400)

    def test_resume_after_evidence(self):
        d = self.desk
        first = d.analyze("A", "RT-102", "OPS", 0)
        self.assertEqual(first["report"]["proof"]["missing"], ["photo"])
        d.supplement("A", "RT-102", "OPS", Supplement(version=1, kind="photo"))
        self.assertEqual(ingest(self.path, "A", "USER", self.batch)["unchanged"], 17)
        restarted = Desk(self.path, self.book)
        self.assertEqual(restarted.analyze("A", "RT-102", "OPS", 2)["state"], "review")
        self.assertEqual([r["version"] for r in restarted.get("A", "RT-102")["events"]], [0, 1, 2, 3])

    def test_rules_change(self):
        self.desk.analyze("A", "RT-103", "OPS", 0)
        with self.assertRaises(Conflict):
            Desk(self.path, Book([])).decide("A", "RT-103", "LEAD", approve)

    def test_parallel_reservations(self):
        ids = ["RT-107", "RT-108"]
        for cid in ids:
            self.desk.analyze("A", cid, "OPS", 0)

        def attempt(cid):
            try:
                return self.desk.decide("A", cid, "LEAD", approve)["state"]
            except Conflict:
                return "blocked"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(attempt, ids))
        self.assertCountEqual(outcomes, ["approved", "blocked"])
        self.assertGreaterEqual(reconcile(self.path, "A")[6]["available"], 0)

    def test_rejection_and_stale_write(self):
        d = self.desk
        d.analyze("A", "RT-103", "OPS", 0)
        d.decide(
            "A", "RT-103", "LEAD", Review(version=1, decision="rejected", reason="invalid_request")
        )
        with self.assertRaises(Conflict):
            d.decide("A", "RT-103", "LEAD", approve)
        self.assertEqual(reconcile(self.path, "A")[2]["reserved"], 0)

    def test_model_cannot_clear_hard_block(self):
        d = Desk(self.path, self.book, lambda role, facts: {"action": "pass", "basis": "clear"})
        self.assertEqual(d.analyze("A", "RT-101", "OPS", 0)["state"], "exceptions")
        with self.assertRaises(Conflict):
            d.decide("A", "RT-101", "LEAD", approve)

    def test_model_failure(self):
        def timeout(role, facts):
            raise TimeoutError()

        for adapter in (timeout, lambda *args: {"action": "pay"}):
            d = Desk(self.path, self.book, adapter)
            v = d.get("A", "RT-103")["version"]
            self.assertIn("model_unavailable", d.analyze("A", "RT-103", "OPS", v)["report"]["issues"])

    def test_model_veto(self):
        calls = []

        def vote(role, facts):
            calls.append(role)
            if role == "evidence":
                return {"action": "escalate", "basis": "incomplete"}
            return {"action": "pass", "basis": "clear"}

        d = Desk(self.path, self.book, vote)
        self.assertEqual(d.analyze("A", "RT-103", "OPS", 0)["report"]["issues"], ["model_dissent"])
        self.assertCountEqual(calls, ["balance", "terms", "evidence"])


class API(Base):
    def setUp(self):
        super().setUp()
        users = [
            dict(name=name, shop=shop, role=role, token=secrets.token_hex(32))
            for name, shop, role in [
                ("OPS", "A", "analyst"),
                ("BOSS", "A", "reviewer"),
                ("OUTSIDE", "B", "reader"),
                ("READ", "A", "reader"),
            ]
        ]
        self.headers = {u["name"]: {"Authorization": "Bearer " + u["token"]} for u in users}
        self.client = TestClient(create_app(self.path, self.book, users))
        self.addCleanup(self.client.close)

    def test_isolation(self):
        self.assertEqual(self.client.get("/v1/cases").status_code, 401)
        outsider = self.headers["OUTSIDE"]
        self.assertEqual(self.client.get("/v1/cases", headers=outsider).json(), [])
        self.assertEqual(self.client.get("/v1/cases/RT-103", headers=outsider).status_code, 404)

    def test_acl_and_version(self):
        path = "/v1/cases/RT-103/"
        self.assertEqual(
            self.client.post(path + "analyze?version=0", headers=self.headers["OPS"]).status_code, 200
        )
        for role in ["READ", "OPS"]:
            self.assertEqual(
                self.client.post(
                    path + "decision", headers=self.headers[role], json=approve.model_dump()
                ).status_code,
                403,
            )
        for code in (200, 409):
            res = self.client.post(
                path + "decision", headers=self.headers["BOSS"], json=approve.model_dump()
            )
            self.assertEqual(res.status_code, code)
        self.assertIn(
            "OD-103,CNY,39900,0,1,32900,7000",
            self.client.get("/v1/reconciliation.csv", headers=self.headers["READ"]).text,
        )

    def test_bulk_and_evidence(self):
        def call(path, **kw):
            return self.client.post("/v1/" + path, headers=self.headers["OPS"], **kw)

        self.assertEqual(
            call("batches", json=self.batch.model_dump(mode="json")).json()["unchanged"], 17
        )
        call("cases/RT-102/analyze?version=0")
        self.assertEqual(
            call("cases/RT-102/evidence", json={"version": 1, "kind": "photo"}).status_code, 200
        )
        self.assertEqual(call("cases/RT-102/analyze?version=2").json()["state"], "review")

    def test_invalid(self):
        bad = self.client.post(
            "/v1/batches", headers=self.headers["OPS"], json={"orders": [{"paid": -1}], "claims": []}
        )
        self.assertEqual(bad.status_code, 422)
        self.assertNotIn("-1", bad.text)
