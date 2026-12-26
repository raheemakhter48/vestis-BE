import io
import json
import os
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from fastapi import HTTPException, Request
from backend.app.core.config import Settings
from backend.app.core.security import admin, digest
from backend.app.core.local import initialize
from backend.app.api.v1.operations import toggle
from backend.app.services.storage import PrivateStorage
from backend.import_catalog import copy
import sqlite3


class Architecture(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "source.db"
        self.target = Path(temp.name) / "target.db"
        initialize(lambda: sqlite3.connect(self.source))

    def test_deployed_configuration(self):
        with patch.dict(os.environ, {"VESTIS_ENV": "production"}, clear=True):
            with self.assertRaises(ValueError):
                Settings.load()

    def test_migration(self):
        output = io.StringIO()
        cfg = Config("backend/alembic.ini", output_buffer=output)
        cfg.attributes["test_url"] = "postgresql+psycopg://offline/db"
        command.upgrade(cfg, "head", sql=True)
        self.assertIn("CREATE TABLE installs", output.getvalue())
        url = "sqlite:///" + self.target.as_posix()
        cfg.attributes["test_url"] = url
        command.upgrade(cfg, "head")
        engine = create_engine(url)
        self.addCleanup(engine.dispose)
        with closing(sqlite3.connect(self.source)) as src, src:
            src.execute("UPDATE stores SET pass='private',email='test@example.org'")
            count = src.execute("SELECT count(*) FROM products").fetchone()[0]
        self.assertEqual(copy(self.source, engine, "demo"), count)
        with self.assertRaises(ValueError):
            copy(self.source, engine, "demo")
        with engine.connect() as db:
            self.assertEqual(
                tuple(db.execute(text("SELECT active,email,pass FROM stores")).one()),
                (0, None, None),
            )
            self.assertEqual(
                db.execute(text("SELECT count(*) FROM products")).scalar(), count
            )

    def test_roles(self):
        key = "x" * 40
        entry = {"role": "auditor", "sha256": digest(key)}

        def check(method):
            with patch.dict(
                os.environ,
                {
                    "VESTIS_OPERATORS": json.dumps({"alice": entry}),
                    "DRAPE_ADMIN_KEY": "",
                },
            ):
                return admin(
                    Request(
                        {
                            "type": "http",
                            "method": method,
                            "headers": [(b"x-admin", key.encode())],
                        }
                    )
                )

        self.assertEqual(check("GET"), "alice")
        with self.assertRaises(HTTPException):
            check("POST")
        entry["role"] = "operator"
        with closing(sqlite3.connect(self.source)) as db, db:
            db.execute("INSERT INTO stores(slug,name) VALUES('abc','Example')")
            db.execute(
                "INSERT INTO sessions(token,store,expires) VALUES('t','abc',123)"
            )
            toggle("abc", db, check("POST"))
            self.assertEqual(
                db.execute("SELECT count(*) FROM sessions").fetchone()[0], 0
            )
            self.assertEqual(
                db.execute("SELECT actor,action FROM operator_audit").fetchone(),
                ("alice", "suspend"),
            )

    def test_internal_tools_disabled(self):
        from backend.app.api.v1 import auth, merchant, products
        from unittest.mock import PropertyMock

        with patch.object(
            Settings, "internal", new_callable=PropertyMock, return_value=False
        ):
            for handler, args in [
                (auth.auth, ("register", None, None)),
                (auth.auth, ("login", None, None)),
                (merchant.topup, ({},)),
                (products.ingest, ({},)),
            ]:
                with (
                    self.subTest(handler=handler.__name__),
                    self.assertRaises(HTTPException) as caught,
                ):
                    handler(*args)
                self.assertEqual(caught.exception.status_code, 404)

    def test_worker_dispatch(self):
        from backend.app.workers import catalog

        with patch.object(catalog, "process") as process:
            catalog.poll.run()
            process.assert_called_once_with(catalog.connect, catalog.sync)
        schedule = catalog.celery.conf.beat_schedule["catalog-poll"]
        self.assertEqual(schedule["task"], catalog.poll.name)

    def test_postgres_driver(self):
        from backend.app.core import database

        settings = Settings(
            "staging",
            "",
            "postgresql+psycopg://offline/db",
            "redis://offline/0",
            "celery",
        )
        with patch.object(database, "options", settings):
            pool = database.engine.__wrapped__()
            try:
                self.assertEqual(pool.dialect.driver, "psycopg")
                self.assertEqual(pool.pool.checkedout(), 0)
            finally:
                pool.dispose()

    def test_storage(self):
        client = Mock()
        store = PrivateStorage(client, "test")
        oid = store.put("a", "s", b"test")
        store.preview("a", "s", oid)
        args = client.generate_presigned_url.call_args.kwargs
        self.assertEqual(args["ExpiresIn"], 120)
        self.assertNotEqual(args["Params"]["Key"], store.key("b", "s", oid))
        with self.assertRaises(ValueError):
            store.delete("a", "../b", oid)
        store.delete("a", "s", oid)
        client.delete_object.assert_called_once_with(**args["Params"])

    def test_private_preview(self):
        from backend.app.api.v1 import portraits
        from backend.app.services.storage import expire
        from fastapi import Response
        from PIL import Image
        from http.cookies import SimpleCookie
        import base64

        secret = portraits.Fernet.generate_key().decode()
        env = dict(
            VESTIS_PORTRAITS="enabled",
            VESTIS_PORTRAIT_KEY=secret,
            VESTIS_STORAGE_ENDPOINT="https://example.test",
            VESTIS_STORAGE_BUCKET="test",
        )

        def request(cookie=""):
            return Request({"type": "http", "headers": [(b"cookie", cookie.encode())]})

        out = io.BytesIO()
        Image.new("RGB", (8, 8)).save(out, "PNG")
        body = {"image": base64.b64encode(out.getvalue()).decode()}
        with (
            patch.dict(os.environ, env),
            patch.object(PrivateStorage, "configured") as factory,
            closing(sqlite3.connect(self.source)) as db,
        ):
            store = factory.return_value
            store.put.return_value = "a" * 48
            store.preview.return_value = "https://example.test/preview"
            for slug in ("first", "second"):
                db.execute("INSERT INTO stores(slug,name) VALUES(?,?)", (slug, slug))
                db.execute(
                    "INSERT INTO installs(store,domain) VALUES(?,?)",
                    (slug, slug + ".myshopify.com"),
                )
            with self.assertRaises(HTTPException):
                portraits.upload("first", request(), Response(), body, db)
            with self.assertRaises(HTTPException):
                portraits.sanitize("invalid")
            store.put.assert_not_called()
            response = Response()
            portraits.upload("first", request(), response, dict(body, consent=True), db)
            self.assertTrue(store.put.call_args.args[-1].startswith(bytes([255, 216])))
            cookies = SimpleCookie(response.headers["set-cookie"])
            req = request("portrait=" + cookies["portrait"].value)
            self.assertIsNone(portraits.preview("second", req, db)["url"])
            self.assertEqual(
                portraits.preview("first", req, db)["url"], store.preview.return_value
            )
            portraits.upload("first", req, Response(), {"delete": True}, db)
            self.assertIsNone(portraits.preview("first", req, db)["url"])
            db.execute("INSERT INTO private_objects VALUES('test','first','s',1)")
            self.assertEqual(expire(db, 0), 0)
            self.assertEqual(expire(db, 2), 1)
            store.delete.assert_called_with("first", "s", "test")
