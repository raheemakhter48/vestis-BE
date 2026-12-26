"""Optional private previews. Require a bucket lifecycle rule before enabling uploads."""

import base64
import io
import json
import os
import secrets
import time

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from PIL import Image, ImageOps

from backend.app.core.database import database
from backend.app.services.storage import PrivateStorage

router = APIRouter(prefix="/stores/{brand}/portrait")
TTL = 1800


def enabled():
    return os.getenv("VESTIS_PORTRAITS") == "enabled" and all(
        os.getenv(key)
        for key in (
            "VESTIS_PORTRAIT_KEY",
            "VESTIS_STORAGE_ENDPOINT",
            "VESTIS_STORAGE_BUCKET",
        )
    )


def sanitize(data):
    try:
        if not isinstance(data, str) or len(data) > 11200000:
            raise ValueError
        raw = base64.b64decode(data, validate=True)
        if len(raw) > 8388608:
            raise ValueError
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 16000000 or getattr(
                image, "is_animated", False
            ):
                raise ValueError
            image.thumbnail((1600, 1600))
            clean = ImageOps.exif_transpose(image).convert("RGB")
            clean.info.clear()
            out = io.BytesIO()
            clean.save(out, "JPEG", quality=88)
            return out.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
        raise HTTPException(
            422, "Select a valid still JPEG, PNG or WebP up to 8 MB and 16 MP"
        )


def scope(brand, req):
    if not enabled():
        raise HTTPException(404)
    cipher = Fernet(os.environ["VESTIS_PORTRAIT_KEY"].encode())
    token = req.cookies.get("portrait", "")
    try:
        tenant, session, oid = json.loads(cipher.decrypt(token.encode(), ttl=TTL))
        if tenant == brand:
            return cipher, (tenant, session, oid)
    except InvalidToken:
        pass
    return cipher, None


def check_store(c, brand):
    if not c.execute(
        "SELECT 1 FROM stores JOIN installs ON slug=store WHERE slug=? AND active=1",
        (brand,),
    ).fetchone():
        raise HTTPException(404)


@router.get("")
def preview(brand: str, req: Request, c=Depends(database)):
    if not enabled():
        return {"enabled": False}
    check_store(c, brand)
    _, current = scope(brand, req)
    if (
        current
        and not c.execute(
            "SELECT 1 FROM private_objects WHERE tenant=? AND session_id=? AND oid=? AND expires>?",
            (*current, time.time()),
        ).fetchone()
    ):
        current = None
    return {
        "enabled": True,
        "url": PrivateStorage.configured().preview(*current) if current else None,
    }


@router.post("")
def upload(brand: str, req: Request, res: Response, data: dict, c=Depends(database)):
    cipher, current = scope(brand, req)
    path = f"/v1/stores/{brand}/portrait"
    if data.get("delete") is True:
        if current:
            PrivateStorage.configured().delete(*current)
            c.execute("DELETE FROM private_objects WHERE oid=?", (current[2],))
        res.delete_cookie("portrait", path=path, secure=True, httponly=True)
        return {"deleted": True}
    check_store(c, brand)
    if data.get("consent") is not True:
        raise HTTPException(422, "Consent required")
    jpeg = sanitize(data.get("image"))
    store = PrivateStorage.configured()
    session = secrets.token_hex(24)
    oid = store.put(brand, session, jpeg)
    try:
        c.execute(
            "INSERT INTO private_objects(oid,tenant,session_id,expires) VALUES(?,?,?,?)",
            (oid, brand, session, time.time() + TTL),
        )
        if current:
            store.delete(*current)
            c.execute("DELETE FROM private_objects WHERE oid=?", (current[2],))
        c.commit()
    except Exception:
        c.rollback()
        store.delete(brand, session, oid)
        raise
    value = cipher.encrypt(json.dumps([brand, session, oid]).encode()).decode()
    res.set_cookie(
        "portrait",
        value,
        max_age=TTL,
        path=path,
        secure=True,
        httponly=True,
        samesite="strict",
    )
    return {"saved": True}
