"""Append-only forecast snapshots with two clocks. No writes to the returns desk."""

import json
import sqlite3
from datetime import date
from pathlib import Path


def connect(path):
    con = sqlite3.connect(path)
    con.execute("""CREATE TABLE IF NOT EXISTS snapshots(
        stream TEXT NOT NULL, effective TEXT NOT NULL, known TEXT NOT NULL,
        payload TEXT NOT NULL, PRIMARY KEY(stream,known), CHECK(effective<=known))""")
    return con


def append(con, key, version):
    for field in ("effective", "known"):
        if date.fromisoformat(version[field]).isoformat() != version[field]:
            raise ValueError("expected ISO date")
    data = json.dumps(version, sort_keys=True, allow_nan=False)
    with con:
        con.execute(
            "INSERT INTO snapshots VALUES(?,?,?,?)", (key, version["effective"], version["known"], data)
        )


def recall(con, key, event, known):
    for value in (event, known):
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError("expected ISO date")
    row = con.execute(
        """SELECT payload FROM snapshots
        WHERE stream=? AND effective<=? AND known<=?
        ORDER BY effective DESC, known DESC LIMIT 1""",
        (key, event, known),
    ).fetchone()
    if row is None:
        raise LookupError("no eligible snapshot")
    return json.loads(row[0])


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("--restore", action="store_true")
    parser.add_argument("--lookup", nargs=3, metavar=("STREAM", "EVENT", "KNOWN"))
    args = parser.parse_args()
    if args.restore:
        if args.database.exists():
            parser.error("restore needs a new database")
        document = json.loads(Path("web/memory.json").read_text(encoding="utf8"))
        db = connect(args.database)
        for stream, study in document["streams"].items():
            for snapshot in study["bank"]:
                append(db, stream, snapshot)
        db.close()
    if args.lookup:
        db = sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            v = recall(db, *args.lookup)
            print(v["effective"], v["known"], len(v["model"]) - 1, "zones")
        finally:
            db.close()
