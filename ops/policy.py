"""Project 2. Effective-dated policy retrieval with section citations and explicit abstention."""

import re
from collections import Counter
from datetime import date
from math import log
from pathlib import Path
from typing import Literal

from langchain_core.runnables import RunnableLambda
from pydantic import Field, TypeAdapter, model_validator

from .ledger import Code, Input


class Rule(Input):
    ref: Code
    market: Code
    category: Code
    reason: Code
    start: date
    end: date | None = None
    days: int = Field(ge=0, le=365, strict=True)
    requires: list[Literal["receipt", "photo"]]
    text: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def interval(self):
        if self.end and self.end <= self.start:
            raise ValueError("empty effective interval")
        return self


class Query(Input):
    market: Code
    category: Code
    reason: Code
    filed: date
    question: str = Field(default="", max_length=300)


def tokens(text):
    words = re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", text.lower())
    return [
        term
        for w in words
        for term in ([w] if w.isascii() or len(w) < 2 else [w[i : i + 2] for i in range(len(w) - 1)])
    ]


class Book:
    def __init__(self, rules):
        self.rules = tuple(rules)
        if len(set(r.ref for r in self.rules)) != len(self.rules):
            raise ValueError("duplicate rule reference")
        self.groups = {}
        for r in self.rules:
            self.groups.setdefault((r.market, r.category, r.reason), []).append(r)
        self.chain = (
            RunnableLambda(self.lookup) | RunnableLambda(self.rank) | RunnableLambda(self.resolve)
        )

    @classmethod
    def read(cls, path):
        return cls(TypeAdapter(list[Rule]).validate_json(Path(path).read_bytes()))

    def lookup(self, q):
        matches = self.groups.get((q.market, q.category, q.reason), [])
        return q, [r for r in matches if r.start <= q.filed and (not r.end or q.filed < r.end)]

    def rank(self, payload):
        q, rules = payload
        corpus = [Counter(tokens(r.text)) for r in rules]
        avg = sum(map(lambda c: sum(c.values()), corpus)) / max(1, len(corpus)) or 1
        freq = Counter(k for c in corpus for k in c)

        def score(c):
            norm = 1.2 * (0.25 + 0.75 * sum(c.values()) / avg)
            return sum(
                log(1 + (len(corpus) - freq[k] + 0.5) / (freq[k] + 0.5)) * 2.2 * c[k] / (c[k] + norm)
                for k in sorted(set(tokens(q.question)))
                if c[k]
            )

        return [r for _, r in sorted(zip(map(score, corpus), rules), key=lambda x: (-x[0], x[1].ref))]

    @staticmethod
    def resolve(rules):
        variants = {(r.days, tuple(sorted(set(r.requires)))) for r in rules}
        state = "missing" if not rules else "conflict" if len(variants) > 1 else "resolved"
        return {
            "status": state,
            "citations": [r.model_dump(mode="json") for r in rules],
            "days": rules[0].days if state == "resolved" else None,
            "requires": sorted(set(rules[0].requires)) if state == "resolved" else [],
        }

    def ask(self, q):
        return self.chain.invoke(q)
