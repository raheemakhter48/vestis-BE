"""Read-only catalog import for authorized stores."""

import json
import re
import urllib.request

PRODUCT_FIELDS = """id handle title productType description category { name } featuredImage { url }
    media(first:20){nodes{ ... on MediaImage {image{url}} } pageInfo{hasNextPage endCursor}}
    collections(first:20){nodes{title} pageInfo{hasNextPage endCursor}}
    variants(first:20){nodes{id title availableForSale price compareAtPrice sku inventoryQuantity image{url} selectedOptions{name value}} pageInfo{hasNextPage endCursor}}
"""
PRODUCTS = """query Catalog($after:String) {
 shop { currencyCode } products(first:10,after:$after,query:"status:active") {
  nodes { """ + PRODUCT_FIELDS + """ }
  pageInfo { hasNextPage endCursor }
 }
}"""
VARIANTS = """query Options($after:String,$id:ID!) {
 product(id:$id) {
  variants(first:100,after:$after) {
   nodes { id title availableForSale price compareAtPrice sku inventoryQuantity image{url} selectedOptions{name value} }
   pageInfo { hasNextPage endCursor }
  }
 }
}"""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def client(domain, token):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}\.myshopify\.com", domain):
        raise ValueError("Bad domain")
    endpoint = "https://" + domain + "/admin/api/2026-10/graphql.json"
    opener = urllib.request.build_opener(NoRedirect)

    def request(query, variables):
        payload = json.dumps(dict(query=query, variables=variables)).encode()
        req = urllib.request.Request(
            endpoint,
            payload,
            {"Content-Type": "application/json", "X-Shopify-Access-Token": token},
        )
        with opener.open(req, timeout=20) as response:
            data = json.load(response)
        if data.get("errors"):
            raise ValueError("Shopify query failed")
        return data["data"]

    return request


def pages(request, product=None):
    after = None
    while True:
        connection = (
            request(VARIANTS, dict(after=after, id=product))["product"]["variants"]
            if product
            else request(PRODUCTS, dict(after=after))["products"]
        )
        yield from connection["nodes"]
        info = connection["pageInfo"]
        if not info["hasNextPage"]:
            break
        if not info["endCursor"] or info["endCursor"] == after:
            raise ValueError("Invalid cursor")
        after = info["endCursor"]


def children(request, p, field):
    connection = p.get(field)
    if not connection:
        if field == "variants":
            yield from pages(request, p["id"])
        return
    query = VARIANTS
    if field != "variants":
        fields = (
            "title" if field == "collections" else "... on MediaImage { image {url} }"
        )
        query = (
            "query More($id:ID!,$after:String){product(id:$id){"
            + field
            + "(first:100,after:$after){nodes{"
            + fields
            + "} pageInfo{hasNextPage endCursor}}}}"
        )
    seen = set()
    while True:
        yield from connection["nodes"]
        info = connection["pageInfo"]
        if not info["hasNextPage"]:
            return
        cursor = info["endCursor"]
        if not cursor or cursor in seen:
            raise ValueError("Invalid cursor")
        seen.add(cursor)
        connection = request(query, dict(id=p["id"], after=cursor))["product"][field]


def read_catalog(request, handle=None):
    from backend.app.services.catalog_data import photo

    currency = ""

    def fetch(query, variables):
        nonlocal currency
        data = request(query, variables)
        currency = data.get("shop", {}).get("currencyCode", currency)
        return data

    if handle is None:
        products = pages(fetch)
    else:
        # Use the same product selection and child pagination as the full sync.
        query = """query Preview($handle:String!) {
          shop { currencyCode }
          productByIdentifier(identifier:{handle:$handle}) {
            status onlineStoreUrl
        """ + PRODUCT_FIELDS + "\n}}"
        item = fetch(query, {"handle": handle})["productByIdentifier"]
        if (not item or item["handle"] != handle or item["status"] != "ACTIVE"
                or not item.get("onlineStoreUrl")):
            return
        products = [item]
    for p in products:
        variants = {}
        details = dict(
            description=p.get("description", ""),
            currency=currency,
            options={},
            images=[],
            collections=[r["title"] for r in children(fetch, p, "collections")],
        )

        def add(image):
            if not image:
                return ""
            url = photo(image["url"])
            if url not in details["images"]:
                details["images"].append(url)
            return url

        add(p.get("featuredImage"))
        for row in children(fetch, p, "media"):
            add(row.get("image"))
        for variant in children(fetch, p, "variants"):
            label = variant["title"]
            if label in details["options"]:
                raise ValueError("Duplicate variant")
            details["options"][label] = dict(
                price=variant.get("price"),
                compare=variant.get("compareAtPrice"),
                available=variant["availableForSale"],
                stock=variant.get("inventoryQuantity"),
                sku=variant.get("sku"),
                image=add(variant.get("image")),
                values=variant.get("selectedOptions", []),
            )
            if variant["availableForSale"]:
                variants[label] = variant["id"].rsplit("/", 1)[-1]
        if not variants:
            continue
        category = p["productType"] or (p.get("category") or {}).get("name") or "Other"
        yield (
            dict(
                handle=p["handle"],
                name=p["title"],
                category=category,
                variants=variants,
                color="#344867",
                details=details,
            ),
            next(iter(details["images"]), ""),
        )
