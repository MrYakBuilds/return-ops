"""Project 1. Append-only order snapshots, case intake and CSV reconciliation."""

import csv
import io
import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, model_validator

Code = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9_-]{0,39}$")]
Cents = Annotated[StrictInt, Field(ge=0, le=10**10)]
Amount = Annotated[StrictInt, Field(gt=0, le=10**10)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Order(Input):
    order_id: Code
    market: Code
    category: Code
    currency: Literal["CNY", "USD", "EUR"]
    delivered: date
    paid: Amount
    credited: Cents

    @model_validator(mode="after")
    def check(self):
        if self.credited > self.paid:
            raise ValueError("credits exceed paid")
        return self


class Claim(Input):
    case_id: Code
    order_id: Code
    filed: date
    amount: Amount
    reason: Code
    receipt: StrictBool
    photo: StrictBool


class Batch(Input):
    orders: list[Order] = Field(max_length=5000)
    claims: list[Claim] = Field(max_length=5000)


class Conflict(Exception):
    pass


def read_csv(path, schema):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        if sorted(reader.fieldnames or []) != sorted(schema.model_fields):
            raise ValueError("Incorrect columns")
        items = []
        for row in reader:
            if len(items) >= 5000:
                raise ValueError("Batch limit exceeded")
            for key in ("paid", "credited", "amount"):
                if key in row:
                    raw = row[key] or ""
                    if not raw.isascii() or not raw.isdigit() or len(raw) > 11:
                        raise ValueError(f"Invalid minor units at row {reader.line_num}")
                    row[key] = int(raw)
            for key in ("photo", "receipt"):
                if key in row:
                    if row[key] not in ("true", "false"):
                        raise ValueError(f"Invalid proof flag at row {reader.line_num}")
                    row[key] = row[key] == "true"
            items.append(schema.model_validate(row))
        return items


def from_files(orders, claims):
    return Batch(orders=read_csv(orders, Order), claims=read_csv(claims, Claim))


SCHEMA = """
CREATE TABLE IF NOT EXISTS orders(
 shop TEXT, oid TEXT, payload TEXT NOT NULL, PRIMARY KEY(shop,oid));
CREATE TABLE IF NOT EXISTS cases(
 shop TEXT, cid TEXT, oid TEXT NOT NULL, payload TEXT NOT NULL,
 state TEXT NOT NULL DEFAULT 'new', version INTEGER NOT NULL DEFAULT 0,
    report TEXT, evidence TEXT DEFAULT '{}', PRIMARY KEY(shop,cid), FOREIGN KEY(shop,oid) REFERENCES orders(shop,oid));
CREATE INDEX IF NOT EXISTS reservations ON cases(shop,oid,state);
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY, shop TEXT NOT NULL, cid TEXT NOT NULL, version INTEGER NOT NULL,
 actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL,
 stamp TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(shop,cid,version));
CREATE TRIGGER IF NOT EXISTS no_edits BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS no_removals BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT,'append only'); END;
"""


@contextmanager
def tx(path, write=False):
    db = sqlite3.connect(path, timeout=8, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def initialize(path):
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
    finally:
        db.close()


def event(db, shop, cid, version, actor, action, detail):
    db.execute(
        "INSERT INTO events(shop,cid,version,actor,action,detail) VALUES(?,?,?,?,?,?)",
        (shop, cid, version, actor, action, json.dumps(detail, ensure_ascii=False)),
    )


def ingest(path, shop, actor, batch):
    result = {"orders": 0, "claims": 0, "unchanged": 0}
    with tx(path, True) as db:
        for o in batch.orders:
            existing = db.execute(
                "SELECT payload FROM orders WHERE shop=? AND oid=?", (shop, o.order_id)
            ).fetchone()
            if existing:
                if existing[0] != o.model_dump_json():
                    raise Conflict("order_id reused with changed data")
                result["unchanged"] += 1
                continue
            db.execute("INSERT INTO orders VALUES(?,?,?)", (shop, o.order_id, o.model_dump_json()))
            result["orders"] += 1
        for c in batch.claims:
            existing = db.execute(
                "SELECT payload FROM cases WHERE shop=? AND cid=?", (shop, c.case_id)
            ).fetchone()
            if existing:
                if existing[0] != c.model_dump_json():
                    raise Conflict("case_id reused with changed data")
                result["unchanged"] += 1
                continue
            match = db.execute(
                "SELECT payload FROM orders WHERE shop=? AND oid=?", (shop, c.order_id)
            ).fetchone()
            if not match or c.filed < Order.model_validate_json(match[0]).delivered:
                raise Conflict("missing order or filing before delivery")
            db.execute(
                "INSERT INTO cases(shop,cid,oid,payload) VALUES(?,?,?,?)",
                (shop, c.case_id, c.order_id, c.model_dump_json()),
            )
            event(db, shop, c.case_id, 0, actor, "new", {"order": c.order_id})
            result["claims"] += 1
    return result


def load(db, shop, cid):
    row = db.execute(
        """SELECT c.*,o.payload AS original FROM cases c
        JOIN orders o USING(shop,oid) WHERE shop=? AND cid=?""",
        (shop, cid),
    ).fetchone()
    if not row:
        raise KeyError("case not found")
    return dict(row)


def balance(db, shop, order):
    reserved = db.execute(
        """SELECT COALESCE(SUM(json_extract(payload,'$.amount')),0)
        FROM cases WHERE shop=? AND oid=? AND state='approved'""",
        (shop, order.order_id),
    ).fetchone()[0]
    return order.paid - order.credited - reserved


def reconcile(path, shop):
    with tx(path) as db:
        rows = db.execute(
            """SELECT oid, original, COUNT(cid) AS cases,
        SUM(CASE WHEN state='approved' THEN amount ELSE 0 END) AS reserved,
        SUM(CASE WHEN state NOT IN ('approved','rejected') THEN amount ELSE 0 END) AS pending
        FROM (SELECT o.oid, o.payload original,c.cid,c.state,json_extract(c.payload,'$.amount') amount
        FROM orders o LEFT JOIN cases c USING(shop,oid) WHERE o.shop=?)
        GROUP BY oid ORDER BY oid""",
            (shop,),
        )
        out = []
        for row in rows:
            o = Order.model_validate_json(row["original"])
            free = o.paid - o.credited - row["reserved"]
            out.append(
                dict(
                    order=o.order_id,
                    currency=o.currency,
                    paid=o.paid,
                    credited=o.credited,
                    cases=row["cases"],
                    reserved=row["reserved"],
                    available=free,
                    pending=row["pending"],
                    exposure=max(0, row["pending"] - free),
                )
            )
        return out


def as_csv(rows):
    stream = io.StringIO(newline="")
    fields = [
        "order",
        "currency",
        "paid",
        "credited",
        "cases",
        "reserved",
        "available",
        "pending",
        "exposure",
    ]
    writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()
