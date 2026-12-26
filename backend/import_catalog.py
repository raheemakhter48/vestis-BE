"""Copy one explicitly selected public catalog into an empty tenant on a migrated database."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path
from sqlalchemy.orm import Session
from backend.app.models.entities import Store, Product
from backend.app.models.schema_v1 import details, imported
from backend.app.core.database import engine


def copy(source, target, slug):
    with (
        closing(
            sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)
        ) as src,
        Session(target) as session,
        session.begin(),
    ):
        src.row_factory = sqlite3.Row
        src.execute("BEGIN")
        row = src.execute(
            "SELECT name FROM stores WHERE slug=? AND active=1", (slug,)
        ).fetchone()
        if not row or session.get(Store, slug):
            raise ValueError("Expected active source and unused target slug")
        session.add(Store(slug=slug, name=row["name"], active=0))
        session.flush()
        # Use new IDs to avoid cross-merchant collisions. Local credentials and
        # access grants never transfer.
        result = src.execute(
            """SELECT p.*,d.metadata,i.image FROM products p
          LEFT JOIN product_details d ON p.id=d.product LEFT JOIN imported i ON p.id=i.product
          WHERE store=? ORDER BY id""",
            (slug,),
        )
        count = 0
        for row in result:
            obj = Product(
                **{
                    k: row[k]
                    for k in (
                        "store",
                        "handle",
                        "name",
                        "category",
                        "color",
                        "variants",
                        "enabled",
                    )
                }
            )
            session.add(obj)
            session.flush()
            if row["metadata"]:
                import json

                meta = json.loads(row["metadata"])
                meta.pop("local_image", None)
                session.execute(
                    details.insert().values(product=obj.id, metadata=json.dumps(meta))
                )
            if row["image"] is not None:
                session.execute(
                    imported.insert().values(product=obj.id, image=row["image"])
                )
            count += 1
        if not count:
            raise ValueError("Source catalog empty")
        return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("slug")
    args = parser.parse_args()
    print(
        copy(args.source, engine(), args.slug), "products staged in an inactive tenant"
    )
