"""Extract only aggregated weekly forecast errors from UCI Online Retail II."""

import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
import requests
from sklearn.ensemble import HistGradientBoostingRegressor

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"


def read():
    resp = requests.get(URL, timeout=120)
    resp.raise_for_status()
    with ZipFile(io.BytesIO(resp.content)) as z:
        raw = z.read("online_retail_II.xlsx")
    sha = hashlib.sha256(raw).hexdigest()
    book = pd.read_excel(
        io.BytesIO(raw),
        sheet_name=None,
        engine="calamine",
        usecols=["Invoice", "StockCode", "Quantity", "InvoiceDate", "Price"],
    )
    df = pd.concat(book.values(), ignore_index=True)
    size = len(df)
    df = df[
        (df.Quantity > 0) & (df.Price > 0) & ~df.Invoice.astype(str).str.upper().str.startswith("C")
    ].copy()
    df["sku"] = df.StockCode.astype(str).str.upper().str.replace(r"\.0$", "", regex=True)
    df = df[df.sku.str.fullmatch("[0-9]{5}[A-Z]*", na=False)].copy()
    start = pd.Timestamp("2009-12-07")
    end = pd.Timestamp("2011-12-05")
    df = df[(df.InvoiceDate >= start) & (df.InvoiceDate < end)].copy()
    df["week"] = (df.InvoiceDate - start).dt.days // 7
    df = df.drop_duplicates(["week", "sku", "Invoice"])
    x = df.groupby(["week", "sku"]).size().unstack(fill_value=0).reindex(range(104), fill_value=0)
    print(size, len(df), x.shape, sha, flush=True)
    return x.to_numpy(float), dict(
        rows=size, events=len(df), sku=x.shape[1], sha256=sha, start=str(start.date())
    )


def features(hist):
    v = hist[-8:].T
    counts = v.sum(1)
    active = counts > 0
    band = np.where(counts < 8, 0, np.where(counts < 32, 1, 2))
    f = np.column_stack([v, v.mean(1), v.std(1), (v > 0).sum(1), v[:, -2:].mean(1)])
    return f[active], active, band[active]


def extract():
    x, meta = read()
    train = []
    for w in range(8, 36):
        f, active, _ = features(x[:w])
        train.append((f, x[w, active]))
    tree = HistGradientBoostingRegressor(
        loss="absolute_error", max_iter=80, max_leaf_nodes=15, random_state=25, early_stopping=False
    )
    tree.fit(*[np.concatenate(a) for a in zip(*train, strict=True)])
    weeks = []
    for w in range(36, 104):
        f, active, band = features(x[:w])
        y = x[w, active]
        preds = np.column_stack([f[:, -1], f[:, 8], np.maximum(tree.predict(f), 0)])
        errs = np.abs(preds - y[:, None])
        groups = []
        for b in range(3):
            mask = band == b
            groups.append(
                dict(
                    n=int(mask.sum()),
                    actual=int(y[mask].sum()),
                    errors=errs[mask].sum(0).round(5).tolist(),
                    blend=round(float(abs(preds[mask].mean(1) - y[mask]).sum()), 5),
                )
            )
        weeks.append(
            dict(date=str((pd.Timestamp(meta["start"]) + pd.Timedelta(weeks=w)).date()), groups=groups)
        )
    Path("weekly.json").write_text(
        json.dumps(dict(meta=meta, weeks=weeks), separators=(",", ":")) + "\n"
    )
    print(len(weeks), sum(g["n"] for r in weeks[8:] for g in r["groups"]))


if __name__ == "__main__":
    extract()
