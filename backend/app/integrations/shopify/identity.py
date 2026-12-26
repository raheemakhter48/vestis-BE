"""Read brand assets and Shopify-managed billing without creating charges."""

import json
import os
import re
import urllib.request
from urllib.parse import urlsplit

from .client import NoRedirect

INFO = """query Merchant {
  shop { name }
  currentAppInstallation { activeSubscriptions { name status test currentPeriodEnd } }
}"""
CREATE = """mutation BrandAccess {
  storefrontAccessTokenCreate(input:{title:"VESTIS brand assets"}) {
    storefrontAccessToken { accessToken }
    userErrors { message }
  }
}"""
LOGO = """query Brand { shop { brand {
  logo { image { url } } squareLogo { image { url } }
} } }"""


def read_logo(domain, token):
    req = urllib.request.Request(
        f"https://{domain}/api/2026-10/graphql.json",
        json.dumps({"query": LOGO}).encode(),
        {
            "Content-Type": "application/json",
            "X-Shopify-Storefront-Access-Token": token,
        },
    )
    with urllib.request.build_opener(NoRedirect).open(req, timeout=8) as response:
        data = json.load(response)
    if data.get("errors"):
        raise ValueError("Brand unavailable")
    brand = data["data"]["shop"]["brand"] or {}
    for field in ("logo", "squareLogo"):
        url = ((brand.get(field) or {}).get("image") or {}).get("url")
        if url:
            parts = urlsplit(url)
            if parts.scheme == "https" and parts.netloc in ("cdn.shopify.com", domain):
                return url
    return None


def fetch(source, domain):
    info = source(INFO, {})
    name = info["shop"]["name"].strip()[:200]
    plans = info["currentAppInstallation"]["activeSubscriptions"]
    result = {"name": name, "plans": json.dumps(plans)}
    try:
        tokens = source(
            "query AssetTokens { shop { storefrontAccessTokens(first:100) { nodes { title accessToken } } } }",
            {},
        )["shop"]["storefrontAccessTokens"]["nodes"]
        token = next(
            (t["accessToken"] for t in tokens if t["title"] == "VESTIS brand assets"),
            None,
        )
        if not token and len(tokens) < 100:
            token = source(CREATE, {})["storefrontAccessTokenCreate"][
                "storefrontAccessToken"
            ]["accessToken"]
        if token:
            result["logo"] = read_logo(domain, token)
    except (ValueError, KeyError, TypeError, OSError):
        pass
    return result


def billing(c, slug):
    row = c.execute(
        "SELECT domain,plans FROM shop_profiles WHERE store=? AND removed IS NULL",
        (slug,),
    ).fetchone()
    if not row:
        return None
    handle = os.getenv("SHOPIFY_APP_HANDLE", "")
    url = None
    if re.fullmatch("[a-z0-9-]+", handle):
        shop = row["domain"].split(".")[0]
        url = f"https://admin.shopify.com/store/{shop}/charges/{handle}/pricing_plans"
    return {"plans": json.loads(row["plans"]) if row["plans"] else None, "url": url}
