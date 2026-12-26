from fastapi import APIRouter, Depends, HTTPException
from backend.app.core.database import database
from backend.app.core.security import owner
import csv
from backend.app.core.config import options
from backend.app.schemas.input import Product
from backend.app.repositories.products import save
from backend.app.services import catalog_data

router = APIRouter()


@router.post("/products")
def edit(p: Product, u=Depends(owner), c=Depends(database)):
    save(c, u["slug"], p)
    return {"saved": True}


@router.post("/products/{pid}/delete")
def delete(pid: int, u=Depends(owner), c=Depends(database)):
    if not c.execute(
        "DELETE FROM products WHERE store=? AND id=?", (u["slug"], pid)
    ).rowcount:
        raise HTTPException(404)
    return {}


@router.post("/import")
def ingest(data: dict[str, str], u=Depends(owner), c=Depends(database)):
    if not options.internal:
        raise HTTPException(404)
    try:
        total = missing = 0
        for raw in catalog_data.csv_products(data["csv"]):
            p = Product(**raw)
            total += 1
            if p.details.get("local_image") is False:
                missing += 1
            if c.execute(
                "SELECT 1 FROM products JOIN imported ON product=id WHERE store=? AND handle=?",
                (u["slug"], p.handle),
            ).fetchone():
                raise HTTPException(
                    409, "CSV handle conflicts with a synced Shopify product"
                )
            save(c, u["slug"], p)
            catalog_data.save_details(c, u["slug"], p.handle, p.details)
    except (ValueError, KeyError, TypeError, csv.Error) as exc:
        raise HTTPException(422, str(exc)[:220])
    return {"imported": total, "missingImages": missing}
