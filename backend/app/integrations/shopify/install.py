"""Standalone Shopify install, authenticated delivery and persistent sync queue."""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
import urllib.parse
import urllib.request
from contextlib import closing, asynccontextmanager
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from .client import NoRedirect

DOMAIN = r"[a-z0-9][a-z0-9-]{0,61}\.myshopify\.com"
CALLBACK = "/v1/shopify/callback"
lock = threading.Lock()


def config():
    base = os.getenv("SHOPIFY_APP_URL", "").rstrip("/")
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+", base) or not all(
        os.getenv(k)
        for k in ("SHOPIFY_CLIENT_ID", "SHOPIFY_CLIENT_SECRET", "SHOPIFY_TOKEN_KEY")
    ):
        raise HTTPException(
            503, "Shopify app credentials and public HTTPS URL are required."
        )
    return base, os.environ["SHOPIFY_CLIENT_ID"], os.environ["SHOPIFY_CLIENT_SECRET"]


def cipher():
    return Fernet(os.environ["SHOPIFY_TOKEN_KEY"].encode())


def exchange(domain, **params):
    _, client, secret = config()
    if not re.fullmatch(DOMAIN, domain):
        raise HTTPException(400, "Invalid shop")
    fields = dict(client_id=client, client_secret=secret, **params)
    req = urllib.request.Request(
        "https://" + domain + "/admin/oauth/access_token",
        urllib.parse.urlencode(fields).encode(),
    )
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=18) as r:
            data = json.load(r)
        expires = int(time.time()) + int(data["expires_in"])
        if not data["access_token"] or not data["refresh_token"]:
            raise ValueError()
        return cipher().encrypt(json.dumps(data).encode()), expires
    except (ValueError, KeyError, OSError) as exc:
        raise HTTPException(
            502, "Shopify authorization failed. Reconnect your shop."
        ) from exc


def access(c, installation):
    with lock:
        if getattr(c, "postgres", False):
            c.execute(
                "SELECT store FROM installs WHERE revision=? FOR UPDATE",
                (installation["revision"],),
            )
        row = c.execute(
            "SELECT * FROM installs WHERE revision=?", (installation["revision"],)
        ).fetchone()
        if not row:
            raise HTTPException(409, "Installation changed")
        try:
            data = json.loads(cipher().decrypt(row["secret"]))
            if row["expires"] < time.time() + 120:
                token, expires = exchange(
                    row["domain"],
                    grant_type="refresh_token",
                    refresh_token=data["refresh_token"],
                )
                c.execute(
                    "UPDATE installs SET secret=?,expires=? WHERE revision=?",
                    (token, expires, row["revision"]),
                )
                c.commit()
                data = json.loads(cipher().decrypt(token))
            if getattr(c, "postgres", False):
                c.commit()
            return data["access_token"]
        except (KeyError, InvalidToken, ValueError):
            raise HTTPException(409, "Reconnect your shop")


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def signed(params, secret):
    query = urllib.parse.urlencode(
        sorted((k, v) for k, v in params.items() if k != "hmac")
    )
    signature = hmac.new(secret.encode(), query.encode(), hashlib.sha256).hexdigest()
    try:
        return abs(
            time.time() - int(params["timestamp"])
        ) < 300 and hmac.compare_digest(signature, params["hmac"])
    except (ValueError, KeyError, TypeError):
        return False


def queue(c, domain):
    c.execute(
        "UPDATE installs SET due=?,state='queued',attempts=0 WHERE domain=?",
        (int(time.time()) + 2, domain),
    )


def process(connect, sync):
    with closing(connect()) as c, c:
        now = int(time.time())
        row = c.execute(
            """SELECT i.*,s.slug FROM installs i JOIN stores s ON s.slug=i.store
            WHERE s.active=1 AND i.due<=? ORDER BY due LIMIT 1""",
            (now,),
        ).fetchone()
        if not row:
            return
        if not c.execute(
            "UPDATE installs SET state='syncing',due=? WHERE revision=? AND due=?",
            (now + 3600, row["revision"], row["due"]),
        ).rowcount:
            return
        c.commit()
        try:
            sync(row, c)
        except Exception as error:
            import logging

            logging.getLogger("vestis").warning(
                "sync_retry type=%s attempt=%s",
                type(error).__name__,
                row["attempts"] + 1,
            )
            c.rollback()
            delay = min(3600, 30 * 2 ** min(7, row["attempts"]))
            c.execute(
                """UPDATE installs SET state='retry',attempts=attempts+1,due=?
                WHERE revision=? AND state='syncing'""",
                (int(time.time()) + delay, row["revision"]),
            )
        else:
            c.execute(
                """UPDATE installs SET state='synced',attempts=0,synced=?,due=?
                WHERE revision=? AND state='syncing'""",
                (int(time.time()), int(time.time()) + 21600, row["revision"]),
            )


def lifetime(connect, sync):
    @asynccontextmanager
    async def lifespan(app):
        stop = threading.Event()

        def worker():
            while not stop.wait(3):
                try:
                    process(connect, sync)
                except Exception:
                    import logging

                    logging.getLogger("drape").error("Shopify queue unavailable")

        if (
            os.getenv("SHOPIFY_CLIENT_ID")
            and os.getenv("VESTIS_QUEUE", "local") == "local"
        ):
            threading.Thread(target=worker, daemon=True).start()
        try:
            yield
        finally:
            stop.set()

    return lifespan


def register(app, database, owner):
    @app.get("/v1/shopify/install")
    def begin(req: Request, shop: str, c=Depends(database)):
        base, client, secret = config()
        if not re.fullmatch(DOMAIN, shop):
            raise HTTPException(400, "Invalid shop domain")
        store = None
        if "hmac" in req.query_params:
            if not signed(req.query_params, secret):
                raise HTTPException(403)
        else:
            merchant = owner(req, c)
            if merchant["domain"] != shop:
                raise HTTPException(409, "Save the shop domain first")
            store = merchant["slug"]
        state = secrets.token_urlsafe(32)
        c.execute("DELETE FROM oauth WHERE expires<?", (time.time(),))
        c.execute(
            "INSERT INTO oauth VALUES(?,?,?,?)",
            (digest(state), store, shop, time.time() + 600),
        )
        query = urllib.parse.urlencode(
            dict(
                client_id=client,
                scope="read_products,read_inventory,unauthenticated_read_product_listings",
                state=state,
                redirect_uri=base + CALLBACK,
            )
        )
        response = RedirectResponse(
            "https://" + shop + "/admin/oauth/authorize?" + query, 303
        )
        response.set_cookie(
            "install_state",
            state,
            max_age=600,
            httponly=True,
            secure=True,
            samesite="lax",
            path=CALLBACK,
        )
        return response

    @app.get(CALLBACK)
    def callback(req: Request, shop: str, state: str, code: str, c=Depends(database)):
        base, _, secret = config()
        if not signed(req.query_params, secret) or not hmac.compare_digest(
            req.cookies.get("install_state", "").encode(), state.encode()
        ):
            raise HTTPException(403, "Invalid Shopify callback")
        flow = c.execute(
            "DELETE FROM oauth WHERE state=? AND domain=? AND expires>? RETURNING store",
            (digest(state), shop, time.time()),
        ).fetchone()
        if not flow:
            raise HTTPException(403, "Expired install")
        c.commit()
        token, expires = exchange(shop, code=code, expiring=1)
        if getattr(c, "postgres", False):
            c.execute("SELECT pg_advisory_xact_lock(hashtext(?))", (shop,))
        else:
            c.execute("BEGIN IMMEDIATE")
        existing = c.execute(
            "SELECT * FROM installs WHERE domain=?", (shop,)
        ).fetchone()
        binding = c.execute(
            "SELECT store,removed FROM shop_profiles WHERE domain=?", (shop,)
        ).fetchone()
        slug = flow["store"]
        if binding and slug and binding["store"] != slug:
            raise HTTPException(409, "Shop already linked")
        if binding and binding["removed"] is not None and not existing:
            slug = binding["store"]
            c.execute(
                "UPDATE stores SET domain=? WHERE slug=? AND domain=''", (shop, slug)
            )
        if existing and slug and slug != existing["store"]:
            raise HTTPException(409, "Shop already linked")
        if (
            slug
            and c.execute(
                "SELECT 1 FROM installs WHERE store=? AND domain<>?", (slug, shop)
            ).fetchone()
        ):
            raise HTTPException(409, "Store already linked")
        if not slug:
            if existing:
                slug = existing["store"]
            else:
                slug = "shop-" + secrets.token_hex(8)
                c.execute(
                    "INSERT INTO stores(slug,name,domain) VALUES(?,?,?)",
                    (slug, "Merchant", shop),
                )
        if not c.execute(
            "SELECT 1 FROM stores WHERE slug=? AND domain=? AND active=1", (slug, shop)
        ).fetchone():
            raise HTTPException(409, "Account unavailable")
        c.execute(
            """INSERT INTO installs(domain,store,secret,expires,revision) VALUES(?,?,?,?,?)
            ON CONFLICT(domain) DO UPDATE SET secret=excluded.secret,expires=excluded.expires,revision=excluded.revision""",
            (shop, slug, token, expires, secrets.token_hex(20)),
        )
        c.execute(
            """INSERT INTO shop_profiles(domain,store,installed) VALUES(?,?,?)
            ON CONFLICT(domain) DO UPDATE SET installed=excluded.installed,removed=NULL""",
            (shop, slug, time.time()),
        )
        c.execute("DELETE FROM sessions WHERE store=?", (slug,))
        queue(c, shop)
        sid = secrets.token_urlsafe(32)
        c.execute(
            "INSERT INTO sessions VALUES(?,?,?)",
            (digest(sid), slug, time.time() + 28800),
        )
        response = RedirectResponse(base + "/dashboard", 303)
        response.set_cookie(
            "sid", sid, secure=True, httponly=True, samesite="lax", max_age=28800
        )
        response.delete_cookie("install_state", path=CALLBACK, secure=True)
        return response

    @app.post("/v1/shopify/webhook")
    async def webhook(req: Request, c=Depends(database)):
        _, _, secret = config()
        raw = await req.body()
        signature = base64.b64encode(hmac.digest(secret.encode(), raw, "sha256"))
        if not hmac.compare_digest(
            signature, req.headers.get("x-shopify-hmac-sha256", "").encode()
        ):
            raise HTTPException(401)
        domain = req.headers.get("x-shopify-shop-domain", "")
        topic = req.headers.get("x-shopify-topic", "")
        if not re.fullmatch(DOMAIN, domain):
            raise HTTPException(400)
        delivery = (
            domain
            + ":"
            + topic
            + ":"
            + (req.headers.get("x-shopify-webhook-id") or signature.decode())
        )
        c.execute("DELETE FROM deliveries WHERE received<?", (time.time() - 172800,))
        if not c.execute(
            "INSERT INTO deliveries VALUES(?,?) ON CONFLICT DO NOTHING",
            (delivery, time.time()),
        ).rowcount:
            return {"received": True}
        profile = c.execute(
            "SELECT * FROM shop_profiles WHERE domain=?"
            + (" FOR UPDATE" if getattr(c, "postgres", False) else ""),
            (domain,),
        ).fetchone()
        triggered = req.headers.get("x-shopify-triggered-at")
        if triggered and profile:
            from datetime import datetime

            try:
                stamp = datetime.fromisoformat(triggered)
                if stamp.tzinfo is None:
                    raise ValueError
            except ValueError:
                raise HTTPException(400, "Invalid event timestamp")
            if stamp.timestamp() < profile["installed"]:
                return {"received": True}
        if topic == "shop/redact":
            if profile and profile["removed"] is not None:
                slug = profile["store"]
                if c.execute(
                    "SELECT 1 FROM stores WHERE slug=? AND email IS NOT NULL", (slug,)
                ).fetchone():
                    c.execute("DELETE FROM shop_profiles WHERE store=?", (slug,))
                    return {"received": True}
                for table in (
                    "events",
                    "ledger",
                    "sessions",
                    "oauth",
                    "operator_audit",
                    "products",
                    "shop_profiles",
                ):
                    c.execute(f"DELETE FROM {table} WHERE store=?", (slug,))
                c.execute("DELETE FROM stores WHERE slug=?", (slug,))
                c.execute("DELETE FROM deliveries WHERE id LIKE ?", (domain + ":%",))
        elif topic == "app/uninstalled":
            if profile and profile["removed"] is None:
                slug = profile["store"]
                c.execute(
                    "DELETE FROM products WHERE store=? AND id IN (SELECT product FROM imported)",
                    (slug,),
                )
                c.execute("DELETE FROM sessions WHERE store=?", (slug,))
                c.execute(
                    "UPDATE private_objects SET expires=0 WHERE tenant=?", (slug,)
                )
                c.execute("DELETE FROM installs WHERE domain=?", (domain,))
                c.execute(
                    "UPDATE shop_profiles SET removed=?,logo=NULL,plans=NULL WHERE domain=?",
                    (time.time(), domain),
                )
                c.execute(
                    "UPDATE stores SET domain='',name='Merchant' WHERE slug=?", (slug,)
                )
        elif topic in ("shop/update", "app_subscriptions/update") or topic.startswith(
            ("products/", "collections/", "inventory_levels/")
        ):
            queue(c, domain)
        return {"received": True}

    @app.get("/v1/shopify/resolve")
    def resolve(shop: str, c=Depends(database)):
        row = c.execute(
            "SELECT slug FROM stores JOIN installs ON store=slug WHERE installs.domain=? AND active=1",
            (shop,),
        ).fetchone()
        if not row:
            raise HTTPException(404)
        return {"slug": row[0]}
