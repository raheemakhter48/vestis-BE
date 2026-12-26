from fastapi import HTTPException
from backend.app.integrations.shopify import (
    install as shop_install,
    client as shopify_sync,
)
from backend.app.services import catalog_data
from backend.app.schemas.input import Product
from backend.app.repositories.products import save
from backend.app.core.database import lock_install


def sync(u, c):
    slug = u["slug"]
    installed = c.execute(
        "SELECT * FROM installs WHERE store=? AND domain=?", (slug, u["domain"])
    ).fetchone()
    if not installed:
        raise HTTPException(409, "Connect this store through Shopify before syncing.")
    if "revision" not in u.keys():
        shop_install.queue(c, installed["domain"])
        return {"queued": True}
    if installed["revision"] != u["revision"]:
        raise HTTPException(409, "Installation changed")
    token = shop_install.access(c, installed)
    try:
        source = shopify_sync.client(u["domain"], token)
        products = [
            (Product(**data), url) for data, url in shopify_sync.read_catalog(source)
        ]
    except (ValueError, KeyError, TypeError, OSError):
        raise HTTPException(
            502, "Shopify sync failed. No catalog changes were applied."
        )
    from backend.app.integrations.shopify.identity import fetch

    profile = None
    if c.execute("SELECT 1 FROM shop_profiles WHERE store=?", (slug,)).fetchone():
        try:
            profile = fetch(source, installed["domain"])
        except (ValueError, TypeError, KeyError, OSError):
            import logging

            logging.getLogger("vestis").warning("shop_profile_unavailable")
    lock_install(c, slug)
    if not c.execute(
        "SELECT 1 FROM stores WHERE slug=? AND active=1 AND domain=?",
        (slug, u["domain"]),
    ).fetchone():
        raise HTTPException(409, "Store settings changed during sync")
    if not c.execute(
        "SELECT 1 FROM installs WHERE store=? AND domain=? AND revision=?",
        (slug, u["domain"], installed["revision"]),
    ).fetchone():
        raise HTTPException(409, "Installation changed")
    if profile:
        if profile["name"]:
            c.execute("UPDATE stores SET name=? WHERE slug=?", (profile["name"], slug))
        c.execute(
            "UPDATE shop_profiles SET plans=? WHERE store=?", (profile["plans"], slug)
        )
        if "logo" in profile:
            c.execute(
                "UPDATE shop_profiles SET logo=? WHERE store=?", (profile["logo"], slug)
            )
    old = {
        r["handle"]: r
        for r in c.execute("SELECT * FROM products WHERE store=?", (slug,))
    }
    synced = {p.handle for p, url in products}
    for handle, r in old.items():
        if handle not in synced:
            c.execute(
                "DELETE FROM products WHERE id=? AND id IN (SELECT product FROM imported)",
                (r["id"],),
            )
    for p, url in products:
        if p.handle in old:
            p.color = old[p.handle]["color"]
            p.enabled = bool(old[p.handle]["enabled"])
        save(c, slug, p)
        catalog_data.save_details(c, slug, p.handle, p.details or {})
        c.execute(
            "INSERT INTO imported SELECT id,? FROM products WHERE store=? AND handle=? ON CONFLICT(product) DO UPDATE SET image=excluded.image",
            (url, slug, p.handle),
        )
    return {"imported": len(products)}
