# VESTIS architecture

## Application boundaries

Next.js handles storefront navigation and the merchant portal. Merchant features live under `frontend/features/merchant`. The Next route at `/v1/*` forwards requests to the private FastAPI origin configured by `DRAPE_API`. Keep that origin private and enforce a 16 MB request limit at the public edge, including for chunked uploads.

The FastAPI entry point is `backend.app.main:app`. Root Python modules preserve existing local imports. API routers live under `backend/app/api/v1`. Core configuration, authentication, persistence, catalog queries, Shopify integration and jobs are in separate packages. SQLAlchemy manages PostgreSQL connections. Existing handlers use parameterized SQL. The migration utility uses ORM entities.

## Environments

- Local and test modes use SQLite by default. The launcher passes the mode to Next. Use separate temporary databases in tests.
- Set `VESTIS_ENV` explicitly on both services for staging or production. Configure `VESTIS_DATABASE_URL` with a PostgreSQL URL, `VESTIS_QUEUE=celery` and `VESTIS_REDIS_URL`. Missing configuration stops deployed API startup.
- Brands authorize through Shopify. Local account creation, password login, CSV import and sandbox credits are disabled in deployed API modes. Keep `DRAPE_DEFAULT_STORE` unset for multi-brand deployment.
- Configure `VESTIS_OPERATORS` as a JSON object keyed by operator name. Each entry has a role of `auditor` or `operator` and a `sha256` field containing the hex digest of a unique random high-entropy API key. Auditors can read the overview. Operators can suspend or reactivate a store. Both actions revoke store sessions and record the actor. Remove compromised keys from configuration and redeploy. Only local mode and tests accept the shared admin key.

## Infrastructure handoff

The Compose file under `infrastructure` describes the staging backend only. It expects variables from the shell or an explicitly supplied env file based on `.env.example`. Keep credentials outside Git. Next.js ships from its own repository. The backend workflow requires the workspace root to be versioned separately.

1. Prepare an empty PostgreSQL database and a restricted Redis instance. Back up existing data. Apply `alembic -c backend/alembic.ini upgrade head` before enabling traffic. The migration creates a fresh schema. It does not update the pilot SQLite file.
2. For an authorized catalog transfer, use `python -m backend.import_catalog SOURCE_DB STORE_SLUG` with a migrated target. The source is read-only. The destination slug must be unused. The copied catalog stays inactive. Sessions, credentials, access grants and local image files remain behind. Verify image URLs and ownership before activation. Shopify brands should install and sync directly.
3. Run a single Celery beat scheduler. Workers claim due installations from SQL. Redis carries polling tasks. Check retries and recovery with a staging store before production. Use a separate Redis namespace per deployment.
4. Configure Shopify credentials as described in [Shopify setup](../shopify/README.md). Exercise install, reconnect, uninstall and cross-store isolation on two development stores.
5. The private storage adapter accepts validated JPEG bytes, scopes keys by tenant and session, and signs previews for 120 seconds. Portraits default to browser memory. Enable private uploads only after configuring lifecycle rules and verifying the expiry worker. See [owner setup](handoff.md).

## Offline checks

Install `backend/requirements-dev.txt` in an isolated Python environment. From the workspace root run:

```powershell
python test_sync.py
python test_merchant.py
python -m unittest backend.tests.test_architecture backend.tests.test_http
Set-Location frontend
.\node_modules\.bin\tsc.cmd --noEmit --incremental false
```

The migration test generates PostgreSQL SQL offline and exercises copying with temporary SQLite databases. Live PostgreSQL, Redis, object storage, Shopify, container deployment and browser integration require separate validation. See [remaining work](README.md).

## Catalog performance check

Median backend handler time over five calls on Windows with 44,446 products. The baseline used read-only SQLite. The second run used an indexed temporary SQLite backup and skipped an unnecessary details join. Filesystem caching and database placement may affect results.

| Handler | Baseline | Temporary copy |
| --- | ---: | ---: |
| Storefront with featured products | 1,183 ms | 26 ms |
| Search for shirt including collection facets | 2,637 ms | 673 ms |
| Merchant page 100 | 63 ms | 7 ms |

Local initialization creates missing indexes on the next API startup. These measurements exclude network, image loading and browser rendering. Production PostgreSQL performance and large-store reconciliation remain unmeasured.
