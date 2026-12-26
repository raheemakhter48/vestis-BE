from fastapi import APIRouter, Depends, HTTPException
from backend.app.core.database import database
from backend.app.core.security import admin

router = APIRouter()


@router.get("/admin", dependencies=[Depends(admin)])
def overview(c=Depends(database)):
    import json

    rows = list(
        map(
            dict,
            c.execute("""SELECT s.slug,s.name,s.active,i.state AS sync,i.attempts,i.synced,p.plans,
        (SELECT count(*) FROM events WHERE store=s.slug AND kind='shop') AS clicks,
        (SELECT count(*) FROM products WHERE store=s.slug) AS total
        FROM stores s LEFT JOIN installs i ON i.store=s.slug LEFT JOIN shop_profiles p ON p.store=s.slug ORDER BY s.name"""),
        )
    )
    for row in rows:
        row["plans"] = json.loads(row["plans"] or "[]")
    return rows


@router.post("/admin/{slug}/toggle", dependencies=[Depends(admin)])
def toggle(slug: str, c=Depends(database), actor=Depends(admin)):
    if slug == "demo":
        raise HTTPException(403)
    if not c.execute(
        "UPDATE stores SET active=1-active WHERE slug=?", (slug,)
    ).rowcount:
        raise HTTPException(404, "Unknown store")
    c.execute(
        "INSERT INTO operator_audit(actor,action,store) SELECT ?,CASE WHEN active=1 THEN 'activate' ELSE 'suspend' END,slug FROM stores WHERE slug=?",
        (actor, slug),
    )
    c.execute("DELETE FROM sessions WHERE store=?", (slug,))
    return {}
