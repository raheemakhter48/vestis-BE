# VESTIS

VESTIS is a multi-brand Shopify app in local development. Next.js serves the customer and operator interfaces. FastAPI serves the API and product photos.

**[Remaining work by phase](docs/README.md)** · [Shopify setup](shopify/README.md)

[Backend architecture and deployment checks](docs/architecture.md)

[Owner setup and staging verification](docs/handoff.md)

## Product decisions

- One public Shopify app supports independent brands. Each store authorizes its own installation. Brands should never need a separate VESTIS signup.
- Local merchant credentials, registration and CSV imports are for internal testing. Deployed API modes disable these tools. Keep the local environment private.
- The local pilot uses SQLite. Shopify tests use simulated responses. Local billing uses sandbox credits. Connected shops read Shopify subscription status. AI generation is offline.

## Project map

| Location | Purpose |
| --- | --- |
| frontend/app and frontend/components | Next.js App Router, TypeScript, Tailwind and responsive customer screens |
| frontend/public | Widget loader, sample CSV, fonts and image assets |
| backend/app/api and backend/app/services | FastAPI, tenant access, product browsing and CSV imports |
| backend/app/integrations/shopify | Shopify authorization, encrypted grants, webhook processing and catalog sync |
| shopify/ | App configuration and theme extension |
| docs/README.md | Release phases and acceptance checks |

## Local development

For a fresh checkout, install Python dependencies with `python -m pip install --target .deps -r requirements.txt` from the root. Install frontend dependencies with `npm.cmd ci` inside `frontend`. The local pilot uses Python 3.14 and Node.js 24.

When you choose to run the project, start FastAPI with `python start.py` from the root and Next.js with `npm.cmd run dev` from `frontend` in another terminal. Open http://127.0.0.1:3000/ and use the same hostname for login and browsing. Port 8061 serves the API only. The alternate `launch.py` launcher requires an existing Next.js production build.

## Internal testing

Use `/login` with the local credentials in `.merchant-login`. On a fresh test database, `python create_test_merchant.py` creates the account once. Never publish the credentials, admin key, image directory configuration or pilot database.

- Import products at `/dashboard#import`. Use `/sample.csv` for the Shopify-style format, or a Myntra styles.csv with id and productDisplayName. For local JPGs, put the absolute image directory in `.styles-images`. Use numeric filenames such as 15970.jpg. Reimporting a handle replaces its variants and photos.
- Inspect `/home/csv-test`, `/collections/csv-test`, `/studio/csv-test` and `/manual/csv-test`. The manual overlay is a local illustration. It does not generate a try-on.
- The generic homepage uses the signed-in merchant, a configured DRAPE_DEFAULT_STORE, or the only active populated non-demo store. Use explicit store URLs when testing several brands.
- The local operator interface is at `/admin`. Keep the operator key private. Use `/widget-demo` for the widget example.

## Verification

Offline checks from the root are `python test_merchant.py` and `python test_sync.py`. The type-only check inside `frontend` is `node_modules/.bin/tsc.cmd --noEmit --incremental false`.

`python smoke.py` requires a running API. `python test_next.py` starts temporary API and Next.js processes and uses headless Edge, Playwright and an existing frontend build. Install Playwright for that suite with `python -m pip install --target .testdeps playwright`.
