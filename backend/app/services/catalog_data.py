import csv
import io
import re
import json
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit
from pathlib import Path

IMAGE_CONFIG = Path(__file__).resolve().parents[3] / ".styles-images"


def styles_folder():
    if not IMAGE_CONFIG.is_file():
        return None
    folder = Path(IMAGE_CONFIG.read_text(encoding="utf-8-sig").strip())
    return folder.resolve() if folder.is_dir() else None


def styles_products(rows):
    folder = styles_folder()
    photos = (
        {p.stem for p in folder.glob("*.jpg") if p.stem.isdigit()} if folder else set()
    )
    seen = set()
    for line, row in enumerate(rows, 2):
        code = (row.get("id") or "").strip()
        if not re.fullmatch("[0-9]{1,16}", code) or code in seen:
            raise ValueError(f"Row {line}: missing or duplicate numeric id")
        seen.add(code)
        # This export has unquoted commas in its final productDisplayName field.
        title = (row.get("productDisplayName") or "").strip()
        if None in row:
            if rows.fieldnames[-1] != "productDisplayName":
                raise ValueError(f"Row {line}: unexpected extra columns")
            title = ",".join([title, *row[None]])
        if not title:
            raise ValueError(f"Row {line}: missing productDisplayName")
        category = (
            row.get("articleType")
            or row.get("subCategory")
            or row.get("masterCategory")
            or "Other"
        )
        groups = list(
            dict.fromkeys(
                row[k]
                for k in ("gender", "masterCategory", "subCategory", "season", "usage")
                if row.get(k)
            )
        )
        color = row.get("baseColour") or ""
        yield dict(
            handle="style-" + code,
            name=title,
            category=category,
            color="#344867",
            variants={"Standard": ""},
            details=dict(
                style_id=code,
                local_image=code in photos,
                description=" · ".join(
                    v for v in (color, row.get("season"), row.get("year")) if v
                ),
                collections=groups,
                options={"Standard": dict(color=color, available=True)},
            ),
        )
    if not seen:
        raise ValueError("No products found")


def photo(url):
    url = url.strip()
    if re.fullmatch(r"/stitch/[0-9a-f]{24}\.jpg", url):
        return url
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or "\\" in url:
        raise ValueError("Use HTTPS image URLs")
    return url


def money(value):
    if not value:
        return None
    try:
        amount = Decimal(value)
        if not amount.is_finite() or amount < 0 or amount > 10**12:
            raise ValueError("Invalid price")
        return str(amount.quantize(Decimal("0.01")))
    except InvalidOperation:
        raise ValueError("Invalid price")


def csv_products(source):
    rows = csv.DictReader(io.StringIO(source.lstrip("\ufeff")))
    if not rows.fieldnames:
        raise ValueError("Empty file")
    rows.fieldnames = [h.strip() for h in rows.fieldnames]
    if {"id", "productDisplayName"}.issubset(rows.fieldnames):
        return styles_products(rows)
    if not {"Title", "Handle"}.issubset(rows.fieldnames):
        raise ValueError("Include Handle and Title columns")
    groups = {}
    for line, raw in enumerate(rows, 2):
        try:
            if None in raw:
                raise ValueError("Check commas and quotes")
            row = {k: (v or "").strip() for k, v in raw.items()}

            def get(*names):
                return next((row[k] for k in names if row.get(k)), "")

            handle = get("Handle")
            if not handle:
                raise ValueError("Missing handle")
            color = get("Color")
            p = groups.setdefault(
                handle,
                dict(
                    handle=handle,
                    name=get("Title"),
                    category=get("Type", "Category", "Product Category") or "Other",
                    color=color
                    if re.fullmatch("#[0-9a-fA-F]{6}", color)
                    else "#344867",
                    variants={},
                    enabled=(get("Status") or "active").lower() == "active",
                    details=dict(
                        description=re.sub(
                            "<[^>]*>", " ", get("Description", "Body (HTML)")
                        ),
                        currency=get("Currency") or "PKR",
                        collections=[],
                        images=[],
                        options={},
                    ),
                ),
            )
            meta = p["details"]
            for title in get("Collections", "Collection").split("|"):
                if title.strip() and title.strip() not in meta["collections"]:
                    meta["collections"].append(title.strip())
            for field in ("Image Src", "Image URL", "Image", "Variant Image"):
                if get(field):
                    url = photo(get(field))
                    if url not in meta["images"]:
                        meta["images"].append(url)
            values = [get(f"Option{i} Value") for i in range(1, 4)]
            label = " / ".join(v for v in values if v) or get("Size", "Variant")
            if not label and not get(
                "Title", "Variant ID", "Variant SKU", "SKU", "Variant Price", "Price"
            ):
                continue
            label = label or "Standard"
            if label in p["variants"]:
                raise ValueError("Duplicate variant")
            p["variants"][label] = get("Variant ID")
            stock = get("Variant Inventory Qty", "Stock", "Inventory quantity")
            meta["options"][label] = dict(
                price=money(get("Variant Price", "Price")),
                compare=money(get("Variant Compare At Price", "Compare At Price")),
                available=not stock
                or int(stock) > 0
                or get("Variant Inventory Policy") == "continue",
                stock=int(stock) if stock else None,
                sku=get("Variant SKU", "SKU"),
                image=get("Variant Image"),
                color=color,
            )
        except ValueError as exc:
            raise ValueError(f"Row {line}: {exc}") from exc
    if not groups:
        raise ValueError("No products found")
    return list(groups.values())


def save_details(c, slug, handle, details):
    c.execute(
        """INSERT INTO product_details
        SELECT id,? FROM products WHERE store=? AND handle=? ON CONFLICT(product) DO UPDATE SET metadata=excluded.metadata""",
        (json.dumps(details), slug, handle),
    )
