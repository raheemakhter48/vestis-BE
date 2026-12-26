"""ASGI requests only. No sockets, real credentials, or production database."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx


class Routes(unittest.IsolatedAsyncioTestCase):
    async def test_storefront(self):
        from backend.app.core.config import options

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.dict(os.environ, {"VESTIS_PORTRAITS": "disabled"}),
        ):
            db = str(Path(tmp) / "test.sqlite3")
            settings = dict(
                environment="test", postgres_url="", db=db, queue="local", redis_url=""
            )
            with patch.dict(options.__dict__, settings):
                from backend.app.main import create_app

                application = create_app()
                transport = httpx.ASGITransport(app=application)
                async with httpx.AsyncClient(
                    transport=transport, base_url="https://test.local"
                ) as client:
                    self.assertEqual((await client.get("/ready")).status_code, 200)
                    response = await client.get("/health")
                    self.assertEqual(response.status_code, 200)
                    self.assertIn("x-request-id", response.headers)
                    response = await client.get("/v1/stores/demo/browse?front=true")
                    self.assertTrue(response.json()["items"])
                    self.assertEqual(response.headers["cache-control"], "no-store")
                    for endpoint in ("/v1/admin", "/v1/dashboard"):
                        response = await client.get(endpoint)
                        self.assertIn(response.status_code, [401, 403])
                    response = await client.post(
                        "/v1/auth/register",
                        json={},
                        headers={"origin": "https://other.local"},
                    )
                    self.assertEqual(response.status_code, 403)
                    response = await client.get("/v1/stores/demo/portrait")
                    self.assertEqual(response.json(), {"enabled": False})
                    self.assertEqual(
                        (await client.get("/v1/stores/demo/identity")).json(), {}
                    )
                    self.assertEqual(
                        (await client.get("/v1/stores/missing/browse")).status_code, 404
                    )
                    self.assertEqual(
                        (
                            await client.get(
                                "/v1/shopify/resolve?shop=unknown.myshopify.com"
                            )
                        ).status_code,
                        404,
                    )
