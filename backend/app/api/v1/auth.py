from fastapi import APIRouter, Depends, HTTPException, Request, Response
from backend.app.core.database import database
import re
import secrets
import hmac
import time
from backend.app.core.security import password, digest
from backend.app.core.config import options
from backend.app.core.database import IntegrityErrors
from backend.app.schemas.input import Credentials

router = APIRouter()


@router.post("/auth/{action}")
def auth(
    action: str,
    req: Request,
    res: Response,
    data: Credentials | None = None,
    c=Depends(database),
):
    if action == "logout":
        c.execute(
            "DELETE FROM sessions WHERE token=?", (digest(req.cookies.get("sid", "")),)
        )
        res.delete_cookie("sid")
        return {}
    if not options.internal:
        raise HTTPException(404)
    if action not in ("login", "register") or not data:
        raise HTTPException(400)
    email = data.email.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(422, "Invalid email")
    c.execute("DELETE FROM attempts WHERE stamp<?", (time.time() - 300,))
    if (
        c.execute("SELECT count(*) FROM attempts WHERE email=?", (email,)).fetchone()[0]
        >= 8
    ):
        raise HTTPException(429, "Try again in five minutes")
    if action == "register":
        if (
            not re.fullmatch("[a-z][a-z0-9-]{2,39}", data.slug)
            or not 1 <= len(data.name.strip()) <= 70
        ):
            raise HTTPException(422, "Check brand name and slug")
        salt = secrets.token_hex(16)
        try:
            c.execute(
                "INSERT INTO stores(slug,name,email,pass) VALUES(?,?,?,?)",
                (data.slug, data.name, email, salt + password(data.password, salt)),
            )
        except IntegrityErrors:
            raise HTTPException(409, "Email or slug in use")
    row = c.execute("SELECT * FROM stores WHERE email=?", (email,)).fetchone()
    if (
        not row
        or not row["active"]
        or not hmac.compare_digest(
            row["pass"][32:], password(data.password, row["pass"][:32])
        )
    ):
        c.execute("INSERT INTO attempts VALUES(?,?)", (email, time.time()))
        c.commit()
        raise HTTPException(401, "Invalid account or password")
    sid = secrets.token_urlsafe(32)
    c.execute(
        "DELETE FROM sessions WHERE expires<? OR token=?",
        (time.time(), digest(req.cookies.get("sid", ""))),
    )
    c.execute(
        "INSERT INTO sessions VALUES(?,?,?)",
        (digest(sid), row["slug"], time.time() + 28800),
    )
    res.set_cookie(
        "sid",
        sid,
        httponly=True,
        samesite="lax",
        secure=options.production or req.url.scheme == "https",
        max_age=28800,
    )
    return {"slug": row["slug"]}
