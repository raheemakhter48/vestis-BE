import hashlib
import hmac
import os
import time
from fastapi import Depends, Request, HTTPException
from .database import database


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def password(p, salt):
    return hashlib.scrypt(
        p.encode(), salt=salt.encode(), n=32768, r=8, p=1, maxmem=67108864
    ).hex()


def owner(req: Request, c=Depends(database)):
    row = c.execute(
        "SELECT stores.* FROM stores JOIN sessions ON slug=store WHERE token=? AND expires>? AND active=1",
        (digest(req.cookies.get("sid", "")), time.time()),
    ).fetchone()
    if not row:
        raise HTTPException(401, "Sign in required")
    return row


def admin(req: Request):
    import json
    from .config import options

    supplied = req.headers.get("x-admin", "")
    if len(supplied) < 24:
        raise HTTPException(403, "Operator key required")
    expected = digest(supplied)
    if options.internal and hmac.compare_digest(
        digest(os.getenv("DRAPE_ADMIN_KEY", "")), expected
    ):
        return "local"
    operators = json.loads(os.getenv("VESTIS_OPERATORS") or "{}")
    for actor, entry in operators.items():
        role = entry.get("role")
        if role not in {"operator", "auditor"}:
            continue
        if not hmac.compare_digest(entry["sha256"], expected):
            continue
        if req.method != "GET" and role != "operator":
            raise HTTPException(403, "Read-only role")
        return actor
    raise HTTPException(403, "Operator key required")
