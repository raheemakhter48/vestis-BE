from fastapi import Request, Response
from functools import lru_cache
from hashlib import sha256
from time import time
from fastapi.responses import JSONResponse
from backend.app.core.config import options
from uuid import uuid4


@lru_cache
def limits():
    from redis.asyncio import Redis

    return Redis.from_url(options.redis_url, socket_timeout=2, socket_connect_timeout=2)


async def throttle(req):
    path = req.url.path
    if not options.production or req.method != "POST" or path == "/v1/shopify/webhook":
        return None
    scope = "admin" if path.startswith("/v1/admin") else "mutation"
    identity = req.cookies.get("sid") or (req.client.host if req.client else "unknown")
    key = f"vestis:{scope}:{sha256(identity.encode()).hexdigest()}:{int(time()) // 60}"
    try:
        async with limits().pipeline(transaction=True) as pipe:
            hits, _ = await pipe.incr(key).expire(key, 120).execute()
    except Exception:
        return JSONResponse({"detail": "Rate limit service unavailable"}, 503)
    if hits > (30 if scope == "admin" or path.endswith("/portrait") else 300):
        return JSONResponse(
            {"detail": "Too many requests"}, 429, headers={"Retry-After": "60"}
        )
    return None


async def guard(req: Request, call_next):
    request_id = uuid4().hex
    req.state.request_id = request_id
    limited = await throttle(req)
    if limited is not None:
        return limited
    if req.method == "POST":
        if req.url.path != "/v1/shopify/webhook" and (
            req.headers.get("origin", str(req.base_url).rstrip("/"))
            != str(req.base_url).rstrip("/")
            or req.headers.get("content-type", "").split(";")[0] != "application/json"
        ):
            return Response(status_code=403)
        content_length = req.headers.get("content-length", "0")
        if (
            not content_length.isdecimal()
            or len(content_length) > 12
            or int(content_length) > 16000000
        ):
            return JSONResponse({"detail": "Request too large"}, 413)
        if len(await req.body()) > 16000000:
            return Response(status_code=413)
    import logging
    from time import monotonic

    started = monotonic()
    res = await call_next(req)
    route = getattr(req.scope.get("route"), "path", "unmatched")
    logging.getLogger("uvicorn.error").info(
        "request id=%s method=%s route=%s status=%d duration_ms=%.1f",
        request_id,
        req.method,
        route,
        res.status_code,
        (monotonic() - started) * 1000,
    )

    res.headers["X-Request-ID"] = request_id
    res.headers["Cache-Control"] = "no-store"
    res.headers["Referrer-Policy"] = "no-referrer"
    res.headers["X-Content-Type-Options"] = "nosniff"
    if not req.url.path.startswith("/embed/"):
        res.headers["X-Frame-Options"] = "DENY"
    return res
