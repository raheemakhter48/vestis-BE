# VESTIS owner setup and staging verification

## Owner inputs

| Item | What to provide |
| --- | --- |
| Shopify | One public app registration, two development shops, the client ID and app handle. Use a secret store for the client secret. Keep public distribution and submission under owner control. |
| Deployment | Public HTTPS domain, private backend network, managed PostgreSQL, Redis, private S3-compatible storage and backup destination. Keep credentials in the deployment environment. |
| Branding | Final platform name and logo, approved support address, privacy policy and terms. Shopify merchant brand assets are separate. |
| Billing | Approved plans, eligibility, limits, trial and refund policy. Set subscription plans in Shopify before enabling the plan link. |
| AI | Approved provider, model access, retention terms, permitted data use and budget. Inference remains disabled. |

## Engineering checks after provisioning

1. Deploy the Next.js repository and backend workspace separately. The existing Git repository under frontend does not include the backend, Compose definition or Shopify extension. Set VESTIS_ENV explicitly on both processes. Use DRAPE_API for private routing and NEXT_PUBLIC_SUPPORT_EMAIL for the approved support inbox. Supply secrets at runtime. Never expose service keys through NEXT_PUBLIC variables.
2. Follow [backend setup](architecture.md) and [Shopify setup](../shopify/README.md). Back up the target, restore into an isolated database, then apply Alembic through 0003_private_objects. Compare row counts, tenant boundaries and session behavior. Keep the previous application revision and pre-migration backup. If a change fails, pause writes, restore to a separate database, validate it, and redirect the previous release. Downgrades can drop data.
3. Expose only Next.js. Cap incoming requests at 16 MB including chunked bodies. Disable query and body logging on the edge. Monitor the private /ready endpoint, worker heartbeat, queue age, sync_retry and private_delete_failed. Verify broker recovery, repeated webhook delivery and restore drills. Route alerts to the owner-approved channel.
4. Test two shops with overlapping product handles. Check consent, theme block activation, selected variant, merchant checkout links, logo fallback, catalog changes, subscription changes, suspension, reinstall and privacy erasure. Confirm anonymous shoppers cannot access merchant endpoints. Test on desktop, mobile, touch and keyboard.
5. Keep VESTIS_PORTRAITS disabled until the private bucket has public access blocked, a short lifecycle rule for private/ objects, appropriate encryption and minimal access permissions. Use a dedicated Fernet key for VESTIS_PORTRAIT_KEY, separate from SHOPIFY_TOKEN_KEY. Use a separate bucket per deployment. Verify uploads, signed reads and deletion against a staging bucket. Ensure the expiry task runs every minute and alert on failed deletions. A cookie gives preview access for 30 minutes. Signed links can last 120 seconds. Physical deletion depends on the scheduled task and storage lifecycle. Disable version history or configure noncurrent-version expiration according to approved retention policy.
6. Test the hosted pricing link, status changes, cancellation and test flags. Usage enforcement, refunds and invoice reporting still depend on the approved billing model. Review legal text and consent before publishing. Confirm external error monitoring and incident contacts. Keep AI claims out of the listing until inference passes acceptance testing.

## Incident response

If a tenant boundary fails, suspend affected shops and pause sync. For cloud storage incidents, disable uploads, revoke affected access keys and preserve the deletion worker with restricted credentials. Review sanitized request IDs and audit records. Restore only verified tenant data, confirm deletion obligations and obtain approval before reopening. Never copy production secrets or customer photos into support tickets.

## Local evidence

The offline tests use temporary databases, mocked Shopify and storage clients, and an in-process HTTP transport. They do not establish that a live Shopify app, payment, cloud upload, browser journey, deployment or restore succeeded. See the [release checklist](README.md).
