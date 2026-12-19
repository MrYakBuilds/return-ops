"""Local API. Operator identities are bound to one shop and role at startup."""

import hmac
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import Field, SecretStr, TypeAdapter

from .desk import Desk, Review, Supplement
from .ledger import Batch, Code, Conflict, Input, as_csv, ingest, initialize, reconcile
from .policy import Query as Search


class Operator(Input):
    name: Code
    shop: Code
    role: Literal["analyst", "reviewer", "reader"]
    token: SecretStr = Field(min_length=32, max_length=160)


def create_app(path, book, users, advisor=None):
    users = TypeAdapter(list[Operator]).validate_python(users)
    keys = [u.token.get_secret_value() for u in users]
    if (
        not users
        or len(keys) != len(set(keys))
        or any(not k.isascii() or not k.isalnum() for k in keys)
        or len(set((u.shop, u.name) for u in users)) != len(users)
    ):
        raise ValueError("unique alphanumeric tokens and distinct identities required")
    initialize(path)
    desk = Desk(path, book, advisor)
    app = FastAPI(title="Return Ops", version="1.0.0", docs_url=None, redoc_url=None)

    def principal(authorization: Annotated[str, Header()] = ""):
        for user, key in zip(users, keys):
            if hmac.compare_digest(authorization.encode(), ("Bearer " + key).encode()):
                return user
        raise HTTPException(401, "authentication required")

    def role(expected):
        def allowed(u: Operator = Depends(principal)):
            if u.role != expected:
                raise HTTPException(403, "role not permitted")
            return u

        return Depends(allowed)

    @app.exception_handler(Conflict)
    async def conflict(request: Request, exc: Conflict):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(KeyError)
    async def absent(request: Request, exc):
        return JSONResponse({"detail": "not found"}, 404)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc):
        return JSONResponse(
            {"detail": "invalid input", "fields": [list(x["loc"]) for x in exc.errors()[:10]]}, 422
        )

    @app.middleware("http")
    async def headers(req, call_next):
        response = await call_next(req)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": "model" if advisor else "rules"}

    @app.post("/v1/batches")
    def batch(body: Batch, u=role("analyst")):
        return ingest(path, u.shop, u.name, body)

    @app.get("/v1/reconciliation.csv", response_class=PlainTextResponse)
    def export(u=Depends(principal)):
        return PlainTextResponse(as_csv(reconcile(path, u.shop)), media_type="text/csv")

    @app.post("/v1/policies/search")
    def policy(body: Search, u=Depends(principal)):
        return book.ask(body)

    @app.get("/v1/cases")
    def queue(
        state: str | None = None,
        after: str = "",
        limit: int = Query(100, ge=1, le=500),
        u=Depends(principal),
    ):
        return desk.queue(u.shop, state, limit, after)

    @app.get("/v1/cases/{cid}")
    def case(cid: Code, u=Depends(principal)):
        return desk.get(u.shop, cid)

    @app.post("/v1/cases/{cid}/analyze")
    def analyze(cid: Code, version: int = Query(ge=0), u=role("analyst")):
        return desk.analyze(u.shop, cid, u.name, version)

    @app.post("/v1/cases/{cid}/evidence")
    def evidence(cid: Code, body: Supplement, u=role("analyst")):
        return desk.supplement(u.shop, cid, u.name, body)

    @app.post("/v1/cases/{cid}/decision")
    def decision(cid: Code, body: Review, u=role("reviewer")):
        return desk.decide(u.shop, cid, u.name, body)

    return app
