from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from contextlib import closing
from backend.app.api.v1 import (
    auth,
    merchant,
    storefront,
    operations,
    products,
    portraits,
    integrations,
)
from backend.app.core.config import options
from backend.app.core.database import connect, database
from backend.app.core.security import owner
from backend.app.integrations.shopify import install
from backend.app.services.sync import sync
from backend.app.middleware.http import guard


def create_app():
    if options.internal and not options.postgres_url:
        from backend.app.core.local import initialize

        initialize(connect)
    app = FastAPI(
        title="VESTIS",
        openapi_url="/openapi.json" if options.internal else None,
        lifespan=install.lifetime(connect, sync),
        docs_url="/docs" if options.internal else None,
        redoc_url=None,
    )
    app.middleware("http")(guard)
    for module in (
        auth,
        storefront,
        products,
        portraits,
        merchant,
        integrations,
        operations,
    ):
        app.include_router(
            module.router, prefix="/v1", tags=[module.__name__.split(".")[-1]]
        )
    install.register(app, database, owner)

    @app.get("/health", include_in_schema=False)
    def health():
        with closing(connect()) as c:
            for table in ("stores", "shop_profiles", "private_objects"):
                c.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
        return {"status": "ok"}

    @app.get("/ready", include_in_schema=False)
    async def readiness():
        from backend.app.middleware.http import limits
        from starlette.concurrency import run_in_threadpool

        try:
            await run_in_threadpool(health)
            if options.queue == "celery":
                await limits().ping()
        except Exception:
            return JSONResponse({"status": "unavailable"}, 503)
        return {"status": "ready"}

    @app.exception_handler(Exception)
    async def unavailable(req: Request, exc: Exception):
        import logging

        logging.getLogger("vestis").error(
            "request_failed id=%s type=%s",
            getattr(req.state, "request_id", "unknown"),
            type(exc).__name__,
        )
        return JSONResponse({"detail": "Unexpected service error"}, status_code=500)

    return app


app = create_app()
