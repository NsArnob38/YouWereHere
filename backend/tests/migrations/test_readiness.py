import asyncio
import sqlite3
from contextlib import closing
from uuid import uuid4

import httpx

from mediamark.api.app import create_app
from mediamark.api.security import Credential, SecurityPolicy
from mediamark.db.database import Database
from mediamark.domain.storage import Device


def test_actual_database_readiness_and_denied_requests_do_not_write(tmp_path):
    token = "a" * 64
    with Database(tmp_path) as database:
        policy = SecurityPolicy(
            port=43123, origin="http://tauri.localhost", credential=Credential(token)
        )
        app = create_app(policy, storage_probe=database.check_ready)

        @app.post("/test-only-mutation")
        async def mutate():
            with database.uow() as work:
                work.devices.add(Device(uuid4(), "Should not be written", "windows"))
                work.commit()
            return {"ok": True}

        async def run():
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1:43123"
                ) as client:
                    headers = {"Authorization": "Bearer " + token}
                    ready = await client.get("/api/v1/ready", headers=headers)
                    assert ready.status_code == 200
                    assert ready.json()["components"]["storage"] == "ready"
                    assert (await client.post("/test-only-mutation")).status_code == 401
                    assert (
                        await client.post(
                            "/test-only-mutation", headers={**headers, "Origin": "null"}
                        )
                    ).status_code == 403
                    assert (
                        await client.post(
                            "/test-only-mutation", headers=headers, content=b"x" * 16385
                        )
                    ).status_code == 413
                    with closing(sqlite3.connect(database.path)) as connection:
                        assert connection.execute("SELECT COUNT(*) FROM devices").fetchone() == (0,)
                        connection.execute("DROP TRIGGER events_no_update")
                        connection.commit()
                    unavailable = await client.get("/api/v1/ready", headers=headers)
                    assert unavailable.status_code == 503
                    assert unavailable.json()["error"]["code"] == "storage_not_ready"

        asyncio.run(run())
