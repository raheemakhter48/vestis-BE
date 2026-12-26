from fastapi import APIRouter, Depends, HTTPException
from backend.app.core.database import database
from backend.app.core.security import owner
import re
from backend.app.repositories.products import catalog
from backend.app.core.config import options

router = APIRouter()


@router.get("/dashboard")
def dashboard(
    u=Depends(owner), c=Depends(database), page: int | None = None, q: str = ""
):
    slug = u["slug"]

    def rows(sql):
        return list(map(dict, c.execute(sql, (slug,))))

    status = rows("SELECT state,synced FROM installs WHERE store=?")
    total = c.execute(
        "SELECT count(*) FROM products WHERE store=?", (slug,)
    ).fetchone()[0]
    matched = total
    ids = None
    if page is not None:
        if not 0 <= page <= 100000:
            raise HTTPException(422)
        clause = " FROM products WHERE store=?"
        args = [slug]
        if q:
            clause += (
                " AND strpos(lower(name),lower(?))>0"
                if getattr(c, "postgres", False)
                else " AND instr(lower(name),lower(?))>0"
            )
            args.append(q)
            matched = c.execute("SELECT count(*)" + clause, args).fetchone()[0]
        page_sql = "SELECT id" + clause + " ORDER BY id LIMIT 50 OFFSET ?"
        ids = [r[0] for r in c.execute(page_sql, (*args, page * 50))]
    from backend.app.integrations.shopify.identity import billing

    return dict(
        billing=billing(c, slug),
        slug=slug,
        internal=options.internal,
        shopify=status[0] if status else None,
        name=u["name"],
        domain=u["domain"],
        products=catalog(c, slug, True, ids),
        total=total,
        matched=matched,
        events=rows(
            "SELECT product,kind,count(*) AS total FROM events WHERE store=? GROUP BY product,kind"
        ),
        ledger=rows("SELECT * FROM ledger WHERE store=? ORDER BY created DESC"),
    )


@router.post("/settings")
def settings(data: dict[str, str], u=Depends(owner), c=Depends(database)):
    domain = data.get("domain", "").lower().strip()
    if domain and not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}\.myshopify\.com", domain):
        raise HTTPException(422, "Use shop-name.myshopify.com")
    if (
        domain != u["domain"]
        and c.execute("SELECT 1 FROM installs WHERE store=?", (u["slug"],)).fetchone()
    ):
        raise HTTPException(409, "Uninstall Shopify before changing this domain")
    if (
        domain != u["domain"]
        and c.execute(
            "SELECT 1 FROM products JOIN imported ON product=id WHERE store=?",
            (u["slug"],),
        ).fetchone()
    ):
        raise HTTPException(409, "Remove synced products before changing the domain.")
    c.execute("UPDATE stores SET domain=? WHERE slug=?", (domain, u["slug"]))
    return {}


@router.post("/billing/top-up")
def topup(data: dict[str, str], u=Depends(owner), c=Depends(database)):
    if not options.internal:
        raise HTTPException(404)
    if not re.fullmatch("[a-f0-9-]{36}", data.get("ref", "")):
        raise HTTPException(422)
    c.execute(
        "INSERT INTO ledger(store,ref,amount) VALUES(?,?,100) ON CONFLICT DO NOTHING",
        (u["slug"], data["ref"]),
    )
    return {"sandbox": True}


@router.post("/events/{pid}/{kind}")
def track(pid: int, kind: str, c=Depends(database)):
    if kind not in ("view", "save", "shop"):
        raise HTTPException(400)
    if not c.execute(
        "INSERT INTO events(store,product,kind) SELECT store,id,? FROM products WHERE id=? AND enabled=1 AND EXISTS(SELECT 1 FROM stores WHERE slug=products.store AND active=1)",
        (kind, pid),
    ).rowcount:
        raise HTTPException(404)
    return {}
