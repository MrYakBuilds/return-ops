"""Build daily counts from the official NYC yellow taxi files. Do not export trip rows."""

import hashlib
import json
import tempfile
from pathlib import Path
from time import sleep

import pyarrow.parquet as pq
import requests

BASE = "https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_"
MONTHS = ("2022-11", "2022-12", "2023-01", "2025-01", "2025-02", "2025-03")


def fetch(url, path):
    for attempt in range(3):
        try:
            with requests.get(url, stream=True, timeout=(15, 90)) as response:
                response.raise_for_status()
                digest = hashlib.sha256()
                with path.open("wb") as f:
                    for chunk in response.iter_content(1024 * 1024):
                        digest.update(chunk)
                        f.write(chunk)
            return digest.hexdigest()
        except requests.RequestException:
            if attempt == 2:
                raise
            sleep(2**attempt)


def collect():
    data = {"sources": [], "streams": {"meter": {}, "zone": {}, "control": {}}}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "trips.parquet"
        for month in MONTHS:
            url = BASE + month + ".parquet"
            sha = fetch(url, path)
            targets = (
                [("meter", "improvement_surcharge")]
                if month < "2025"
                else [("zone", "cbd_congestion_fee"), ("control", "improvement_surcharge")]
            )
            frame = pq.read_table(
                path,
                columns=[
                    "tpep_pickup_datetime",
                    "PULocationID",
                    "payment_type",
                    "RatecodeID",
                    *[v for k, v in targets],
                ],
            ).to_pandas()
            stamp = frame.tpep_pickup_datetime
            base = frame[
                frame.payment_type.isin([1, 2])
                & frame.RatecodeID.eq(1)
                & frame.PULocationID.between(1, 263)
                & stamp.dt.to_period("M").eq(month)
            ].copy()
            base["day"] = base.tpep_pickup_datetime.dt.day
            stats = dict(month=month, sha256=sha, total=len(frame), eligible=len(base), samples={})
            for name, key in targets:
                rows = base.loc[
                    base[key].notna() & base[key].ge(0), ["day", "PULocationID", key]
                ].copy()
                rows["positive"] = rows[key].gt(0) if name == "zone" else rows[key].round(2).eq(1)
                stats["samples"][name] = len(rows)
                counts = rows.groupby(["day", "PULocationID"]).positive.agg(["size", "sum"])
                for (day, zone), (n, y) in zip(counts.index, counts.to_numpy()):
                    data["streams"][name].setdefault(f"{month}-{day:02}", []).append(
                        [int(zone), int(n), int(y)]
                    )
                del rows
            data["sources"].append(stats)
            print(month, stats["samples"], flush=True)
            del frame, base, stamp
            Path("counts.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf8")
    return data


if __name__ == "__main__":
    collect()
