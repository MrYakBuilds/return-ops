"""Local batch measurements. Does not send requests to a model or a shop."""

import argparse
import tempfile
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from .desk import Desk, query_for
from .ledger import Batch, from_files, ingest, initialize, reconcile
from .policy import Book


def measure(label, fn, n):
    samples = []
    for i in range(n):
        start = perf_counter()
        fn(i)
        samples.append((perf_counter() - start) * 1000)
    print(
        f"{label}: n={n} median={median(samples):.2f}ms p95={quantiles(samples, n=100, method='inclusive')[94]:.2f}ms"
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--size", type=int, default=2000)
    args = p.parse_args()
    if not 100 <= args.size <= 5000:
        p.error("choose 100..5000")
    b = from_files("fixtures/orders.csv", "fixtures/claims.csv")
    sample = Batch(
        orders=[b.orders[2].model_copy(update={"order_id": f"O{i}"}) for i in range(args.size)],
        claims=[
            b.claims[2].model_copy(update={"case_id": f"C{i}", "order_id": f"O{i}"})
            for i in range(args.size)
        ],
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "bench.db"
        initialize(path)
        book = Book.read("fixtures/policies.json")
        desk = Desk(path, book)
        start = perf_counter()
        print(ingest(path, "DEMO", "OPS", sample))
        print(f"First batch {(perf_counter() - start) * 1000:.2f}ms")
        measure("Reimport", lambda _: ingest(path, "DEMO", "OPS", sample), 5)
        measure("Reconcile", lambda _: reconcile(path, "DEMO"), 10)
        measure("Policy", lambda _: book.ask(query_for(b.orders[2], b.claims[2])), 100)
        measure("Graph with storage", lambda i: desk.analyze("DEMO", f"C{i}", "OPS", 0), 100)
        assert len(reconcile(path, "DEMO")) == args.size


if __name__ == "__main__":
    main()
