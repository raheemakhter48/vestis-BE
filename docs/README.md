# VESTIS remaining work

[Workspace](../README.md) · [Shopify configuration](../shopify/README.md)

See [architecture and verification](architecture.md) for the implemented modules and remaining infrastructure tests. Unchecked items include work awaiting integration checks.

The phases are in recommended delivery order. Check a box only after the corresponding behavior has been verified. Existing offline tests cover parts of the implementation. Live Shopify installation, payments, AI inference and production deployment are still unverified.

## Implementation status

See [owner setup and release checks](handoff.md). The checklist below tracks release acceptance. Mock and offline passes are recorded separately from deployment results.

- [x] Simulate install, sync, uninstall, reinstall, delayed delivery and shop erasure across isolated stores.
- [x] Verify brand metadata, subscription snapshots and tenant isolation with mocked Shopify responses.
- [x] Exercise private image validation, consent, scope, expiry and removal with a fake storage client.
- [x] Issue in-process API requests for health, readiness, storefront, origin and access checks.
- [x] Add PostgreSQL migration scripts, worker scheduling, API and frontend checks.

## Phase 1 — Internal access and brand isolation

- [ ] Restrict merchant registration, local login, CSV upload and sandbox credit tools to internal testing. Enforce access in both Next.js and FastAPI.
- [ ] Separate operator permissions from Shopify store permissions. Replace the shared local admin key with authenticated roles, revocation and an audit log.
- [ ] Provision brands through Shopify authorization without a second account or password. Preserve store identity across reconnects and define reinstall behavior.
- [ ] Keep tenant context across homepage, upload, product, studio, wardrobe, compare and embedded navigation. Remove ambiguous default-store behavior in production.
- [ ] Prevent cross-store reads or writes to private assets, sessions, billing, events and jobs. Isolate local test files from production.

**Exit check** — Two unrelated stores can use the same product handle. Suspending, reconnecting or uninstalling one leaves the other unchanged. A public user cannot invoke internal testing endpoints.

## Phase 2 — Production data and infrastructure

- [ ] Move SQLite to PostgreSQL with versioned migrations, tenant constraints, indexes, a rollback plan and a tested restore.
- [ ] Move background processing to durable workers with deduplication, retries, rate limits, backoff and per-store fairness.
- [ ] Set up staging HTTPS, secret storage, encrypted backups, private object storage and expiring media URLs.
- [ ] Add health checks, structured logs, monitoring and alerts. Exclude tokens, customer images and sensitive OAuth parameters from logs.
- [ ] Benchmark catalog browsing, filtering, dashboard pagination and reconciliation at the scale of the 44,446-product test import.

**Exit check** — Restore staging from backup, restart a worker during a sync and verify that no data is duplicated or lost. Record latency and error rates.

## Phase 3 — Public Shopify app and automatic sync

- [ ] Register the shared VESTIS app. Verify the app identity, public distribution choice and HTTPS endpoints before committing the distribution setting. Keep credentials out of source control.
- [ ] Replace configuration placeholders. Test install, consent, callback, token renewal, revocation and reinstall on two independent development stores.
- [ ] Validate initial import and subsequent updates for galleries, categories, collections, variants, discounts, stock and product removal.
- [ ] Verify webhook signatures, duplicate and delayed deliveries, missed-event recovery, uninstall cleanup and privacy requests.
- [ ] Validate the product theme block on desktop and mobile. Retain the selected product and variant through the popup and merchant checkout.

**Exit check** — Both stores install the same app without VESTIS signup. Catalog changes appear automatically and checkout opens the correct store and variant.

## Phase 4 — Brand identity and customer experience

- [ ] Import authorized store names, logos and brand colors. Provide a text fallback for missing logos. Keep the main VESTIS identity distinct from each brand storefront.
- [ ] Review desktop and mobile screens against the approved Stitch designs. Replace remaining placeholders and unverified marketing or privacy claims.
- [ ] Complete photo consent, validation, session reuse, deletion and retention. Keep saved looks and history private to each customer and store.
- [ ] Complete comparison, wardrobe, profile, empty states, accessibility, retry and failure flows. Preserve the selected style across navigation.

**Exit check** — Test both brands with different branding and missing assets. Complete a mobile customer journey with no sample products, misleading generated results or cross-brand navigation.

## Phase 5 — AI and stylist integration

**Decision pending** — The owner will provide AI and LLM direction. Confirm model licensing, permitted data use, quality targets and cost limits before integration.

- [ ] Benchmark authorized garments across supported categories, body shapes and skin tones. Record identity, color, embroidery, anatomy, latency and cost.
- [ ] Implement photo checks, pose and garment preprocessing, inference routing, private results, cancellation, retries and failed-job credit refunds.
- [ ] Connect generation, result, before-and-after comparison and saved looks. Disable unsupported products and label conceptual previews.
- [ ] Connect the stylist to the active store catalog and available variants. Verify that recommendations stay within that store.

**Exit check** — Approved benchmarks pass. Failed jobs do not double-charge. Deletion removes the source, derived images and cached results according to the retention policy.

## Phase 6 — Billing and owner operations

- [ ] Choose subscription plans, trial periods, quotas, metered usage and refund rules. Validate the Shopify billing flow in test mode.
- [ ] Add per-brand subscription status, usage, invoices, worker health, failed jobs and support actions to the operator dashboard.
- [ ] Verify analytics for views, saves, try-ons and checkout clicks. Report purchases only when attribution is authorized and verified.

**Exit check** — Replay payment events, change plans, cancel a subscription and reconcile usage without affecting another brand.

## Phase 7 — Review and rollout

- [ ] Complete privacy policy, terms, support contacts, incident response and data deletion documentation.
- [ ] Run cross-tenant access, accessibility, load, browser and end-to-end tests. Rehearse rollback and recovery.
- [ ] Prepare the Shopify listing, screenshots, pricing, reviewer access and instructions. Submit for public app review after the advertised features work.
- [ ] Pilot with authorized brands, monitor sync errors and costs, then expand onboarding. Document the app listing link and theme activation steps.

**Exit check** — Shopify approval, live installation, merchant acceptance and a tested rollback are recorded before wider release.
