from fastapi import APIRouter, Depends, HTTPException, Request
from backend.app.core.database import database
import time
import re
import os
import json
from fastapi.responses import FileResponse
from backend.app.core.config import options
from backend.app.core.security import digest
from backend.app.repositories.products import catalog
from backend.app.services import catalog_data

router = APIRouter()


@router.get("/storefront")
def active_store(req: Request, c=Depends(database)):
    row = c.execute(
        """SELECT slug FROM stores JOIN sessions ON store=slug
        WHERE active=1 AND expires>? AND token=?""",
        (time.time(), digest(req.cookies.get("sid", ""))),
    ).fetchone()
    if row:
        return {"slug": row[0]}
    default = os.getenv("DRAPE_DEFAULT_STORE")
    if (
        default
        and c.execute(
            "SELECT 1 FROM stores WHERE slug=? AND active=1", (default,)
        ).fetchone()
    ):
        return {"slug": default}
    if not options.internal:
        return {"slug": None}
    candidates = c.execute("""SELECT slug FROM stores WHERE active=1 AND slug!='demo'
        AND EXISTS(SELECT 1 FROM products WHERE store=slug AND enabled=1) LIMIT 2""").fetchall()
    return {"slug": candidates[0][0] if len(candidates) == 1 else None}


@router.get("/stores/{brand}/browse")
def browse(
    brand: str,
    page: int = 0,
    category: str = "",
    collection: str = "",
    q: str = "",
    handle: str = "",
    saved: str = "",
    front: bool = False,
    facets: bool = True,
    c=Depends(database),
):
    if page < 0 or page > 100000 or len(saved) > 4096:
        raise HTTPException(422)
    if not c.execute(
        "SELECT 1 FROM stores WHERE slug=? AND active=1", (brand,)
    ).fetchone():
        raise HTTPException(404, "Unknown store")
    pg = getattr(c, "postgres", False)
    where = " FROM products p"
    if collection:
        where += " JOIN product_details d ON d.product=p.id"
    where += " WHERE p.store=? AND p.enabled=1"
    args = [brand]
    search = (
        "strpos(lower(p.name),lower(?))>0" if pg else "instr(lower(p.name),lower(?))>0"
    )
    membership = (
        "EXISTS(SELECT 1 FROM jsonb_array_elements_text(d.metadata::jsonb->'collections') j(value) WHERE value=?)"
        if pg
        else "EXISTS(SELECT 1 FROM json_each(d.metadata,'$.collections') WHERE value=?)"
    )
    for value, condition in [
        (category, "p.category=?"),
        (q, search),
        (collection, membership),
    ]:
        if value:
            where += " AND " + condition
            args.append(value)
    if saved:
        selected = [int(i) for i in saved.split(",") if re.fullmatch("[0-9]{1,16}", i)][
            :100
        ]
        where += (
            " AND p.id IN (SELECT value::bigint FROM jsonb_array_elements_text(?::jsonb))"
            if pg
            else " AND p.id IN (SELECT value FROM json_each(?))"
        )
        args.append(json.dumps(selected))
    total = c.execute("SELECT count(*)" + where, args).fetchone()[0]
    page_sql = "SELECT p.id" + where + " ORDER BY p.id LIMIT 48 OFFSET ?"
    ids = [r[0] for r in c.execute(page_sql, (*args, page * 48))]
    if handle and page == 0:
        row = c.execute(
            "SELECT p.id" + where + " AND p.handle=?", (*args, handle)
        ).fetchone()
        if row and row[0] not in ids:
            ids.append(row[0])
    result = dict(items=catalog(c, brand, ids=ids), total=total)
    if front or (not handle and facets):
        groups = c.execute(
            """SELECT category,count(*) AS n,min(id) AS first FROM products
            WHERE store=? AND enabled=1 GROUP BY category ORDER BY n DESC,category""",
            (brand,),
        ).fetchall()
        result["categories"] = [r[0] for r in groups]
        if front:
            result["featured"] = catalog(c, brand, ids=[r[2] for r in groups[:3]])
        else:
            expansion = (
                "CROSS JOIN LATERAL jsonb_array_elements_text(d.metadata::jsonb->'collections') j(value)"
                if pg
                else "JOIN json_each(d.metadata,'$.collections') j"
            )
            result["collections"] = [
                r[0]
                for r in c.execute(
                    f"""SELECT DISTINCT j.value FROM products p
                JOIN product_details d ON d.product=p.id {expansion}
                WHERE p.store=? AND p.enabled=1 ORDER BY j.value""",
                    (brand,),
                )
            ]
    return result


@router.post("/stores/{brand}/preview/{handle}")
def recover_preview(brand: str, handle: str, c=Depends(database)):
    from backend.app.services.sync import recover_product

    if not re.fullmatch("[a-z0-9-]{1,255}", handle):
        raise HTTPException(404)
    return recover_product(c, brand, handle)


@router.get("/stores/{brand}/products")
def products(brand: str, c=Depends(database)):
    return catalog(c, brand)


@router.get("/stores/{brand}/photos/{code}")
def style_photo(brand: str, code: str, c=Depends(database)):
    if not options.internal:
        raise HTTPException(404)
    folder = catalog_data.styles_folder()
    if not folder or not re.fullmatch("[0-9]{1,16}", code):
        raise HTTPException(404)
    row = c.execute(
        """SELECT metadata FROM product_details JOIN products ON products.id=product
        JOIN stores ON slug=store WHERE store=? AND handle=? AND active=1 AND enabled=1""",
        (brand, "style-" + code),
    ).fetchone()
    info = json.loads(row[0]) if row else {}
    path = (folder / (code + ".jpg")).resolve()
    if (
        not info.get("local_image")
        or info.get("style_id") != code
        or path.parent != folder
        or not path.is_file()
    ):
        raise HTTPException(404)
    return FileResponse(path, media_type="image/jpeg")


@router.get("/stores/{brand}/identity")
def identity(brand: str, c=Depends(database)):
    row = c.execute(
        """SELECT s.name,p.logo FROM stores s JOIN shop_profiles p ON s.slug=p.store
        WHERE s.slug=? AND s.active=1 AND p.removed IS NULL""",
        (brand,),
    ).fetchone()
    return dict(row) if row else {}
