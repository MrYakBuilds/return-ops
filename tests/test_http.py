"""Exercise the actual loopback server using a temporary DB and test-only identities."""

import secrets
import socket
import tempfile
import threading
import time
from pathlib import Path
from unittest import TestCase

import httpx
import uvicorn

from ops.api import create_app
from ops.ledger import from_files
from ops.policy import Book


class Loopback(TestCase):
    def test_flow(self):
        people = [
            dict(shop="SAMPLE", name=r.upper(), role=r, token=secrets.token_hex(32))
            for r in ["analyst", "reviewer"]
        ]
        with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
            app = create_app(Path(folder) / "flow.db", Book.read("fixtures/policies.json"), people)
            sock.bind(("127.0.0.1", 0))
            server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
            t = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
            t.start()
            try:
                for _ in range(100):
                    if server.started:
                        break
                    time.sleep(0.05)
                self.assertTrue(server.started)
                with httpx.Client(
                    base_url=f"http://127.0.0.1:{sock.getsockname()[1]}/v1/", trust_env=False
                ) as c:
                    c.headers["Authorization"] = "Bearer " + people[0]["token"]
                    batch = from_files("fixtures/orders.csv", "fixtures/claims.csv")
                    self.assertEqual(
                        c.post("batches", json=batch.model_dump(mode="json")).json()["claims"], 9
                    )
                    case = "cases/RT-102/"
                    self.assertEqual(c.post(case + "analyze?version=0").json()["state"], "exceptions")
                    self.assertEqual(
                        c.post(case + "evidence", json={"version": 1, "kind": "photo"}).json()[
                            "version"
                        ],
                        2,
                    )
                    self.assertEqual(c.post(case + "analyze?version=2").json()["state"], "review")
                    c.headers["Authorization"] = "Bearer " + people[1]["token"]
                    decision = {"version": 3, "decision": "approved", "reason": "verified"}
                    self.assertEqual(
                        c.post(case + "decision", json=decision).json()["state"], "approved"
                    )
                    self.assertEqual(c.post(case + "decision", json=decision).status_code, 409)
                    self.assertEqual(len(c.get(case[:-1]).json()["events"]), 5)
            finally:
                server.should_exit = True
                t.join(timeout=5)
                self.assertFalse(t.is_alive())
