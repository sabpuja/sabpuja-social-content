# Proposed Hermes integration (not executed)

For the existing Docker Hermes container and sabpujasocial profile, clone the public repository without authentication:

```sh
git clone https://github.com/sabpuja/sabpuja-social-content.git
cd sabpuja-social-content
git fetch origin main
git checkout main
git pull --ff-only origin main
git rev-parse HEAD
git rev-parse origin/main
```

Use a dedicated read-only checkout, reviewed main commit and pinned runtime dependencies. Abort if HEAD differs from fetched origin/main or the checkout has local changes. Validate with scripts/validate_content.py and select today's Asia/Kolkata package using scripts/get_daily_post.py. Reject no_content, errors, historical dates, premature schedule times, disabled publishing or dry-run for actual mutations. Verify the exact ordered SHA-based raw URLs, content type, image dimensions, reachability and platform limits. If GitHub URLs are incompatible, test a restricted HTTPS media endpoint on the VPS using verified identical bytes and immutable names. No existing VPS changes are part of this setup.

Discover the installed composio-social MCP tools and inspect the live schemas, permissions, publishing and comment capabilities. Tool names and parameters require live verification. Use the exact approved platform captions and append only the approved hashtags when enabled; do not alter artwork or text. Create the Instagram carousel and Facebook multi-image post using each verified supported operation. Verify the resulting published object and record platform-specific post IDs. Add the approved comment where supported, and pin only if the verified platform capability exists.

Maintain a private SQLite ledger outside the repository, unique on (post_id, platform), storing commit SHA, request/attempt status, verified remote post ID, time and comment status. Lock the publishing slot before mutation. Record an uncertain response as pending reconciliation; search/verify remote publication before any retry. If one platform succeeds, retry only a verified failed platform. Keep comments separate so comment retries never repeat the post. Limit retries to configured maximum; record missing content as skipped and never silently backfill.

Proposed Hermes cron at 07:00 Asia/Kolkata each day; verify actual scheduler syntax, timezone and locking in the installed version. Begin in dry-run mode, verify both platforms' actual tool schemas, URL compatibility, ledger recovery, duplicate/partial/ambiguous outcomes and comment support. Run controlled owner-authorized publication tests separately before enabling live publishing. No integration, cron, credentials or VPS changes have been performed here.