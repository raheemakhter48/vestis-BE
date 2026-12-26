import re
import json
from fastapi import HTTPException

routes = {"kurta": "upper_body", "shirt": "upper_body", "dress": "full_body"}


def catalog(c, slug, private=False, ids=None):
    store = c.execute(
        "SELECT * FROM stores WHERE slug=? AND active=1", (slug,)
    ).fetchone()
    if not store:
        raise HTTPException(404, "Unknown store")
    result = []
    sql = "SELECT products.*, imported.image,metadata FROM products LEFT JOIN imported ON imported.product=id LEFT JOIN product_details d ON d.product=id WHERE store=?"
    args = [slug]
    if ids is not None:
        if not ids:
            return []
        sql += " AND id IN (" + ",".join("?" for _ in ids) + ")"
        args.extend(ids)
    for p in c.execute(sql + " ORDER BY id", args):
        item = dict(p)
        variants = json.loads(item.pop("variants"))
        details = json.loads(item.pop("metadata") or "{}")
        if details.pop("local_image", False):
            details["images"] = [f"/v1/stores/{slug}/photos/{details['style_id']}"]
        if not private and not p["enabled"] and slug != "demo":
            continue
        item.update(details)
        if details.get("images"):
            item["image"] = details["images"][0]
        if not private:
            variants = {
                k: v
                for k, v in variants.items()
                if details.get("options", {}).get(k, {}).get("available", True)
            }
            for info in details.get("options", {}).values():
                info.pop("sku", None)
        item.update(
            route=routes.get(p["category"].lower())
            if p["enabled"] and variants
            else None,
            sizes=list(variants),
            brand=store["name"],
        )
        base = "https://" + store["domain"] + "/products/" + p["handle"]
        item["links"] = (
            {k: base + ("?variant=" + v if v else "") for k, v in variants.items()}
            if store["domain"]
            else {}
        )
        if private:
            item["variants"] = variants
        result.append(item)
    return result


def save(c, slug, p):
    for k, v in p.variants.items():
        if not k.strip() or len(k) > 255 or not re.fullmatch("[0-9]{0,24}", v):
            raise HTTPException(422, "Invalid variant")
    c.execute(
        """INSERT INTO products(store,handle,name,category,color,variants,enabled) VALUES(?,?,?,?,?,?,?)
    ON CONFLICT(store,handle) DO UPDATE SET name=excluded.name,category=excluded.category,color=excluded.color,variants=excluded.variants,enabled=excluded.enabled""",
        (
            slug,
            p.handle,
            p.name,
            p.category,
            p.color,
            json.dumps(p.variants),
            int(p.enabled),
        ),
    )
