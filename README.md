# SabPuja Social Content

SabPuja creates Hindu devotional, festival, spiritual and educational content for Instagram and Facebook. This public repository is the curated source of approved carousel artwork, captions, scheduling metadata and brand references for SabPuja's social publishing workflow.

## Architecture

```mermaid
flowchart TD
  A[ChatGPT / Gemini] --> B[Approved content]
  B --> C[Public GitHub repository]
  C --> D[Hermes Agent on Hostinger VPS]
  D --> E[Composio MCP]
  E --> F[Instagram]
  E --> G[Facebook]
```

Implemented here: file contracts, templates, draft scaffolding, deterministic calendar, validation, read-only daily selection and CI. Planned separately: Hermes integration, immutable media delivery compatibility tests, Composio publishing, platform verification, private ledger and scheduling. Publishing remains disabled and dry-run is enabled. Nothing in this repository calls social media or AI APIs.

## Repository structure

| Path | Purpose |
|---|---|
| `brand-assets/` | Approved design references, pending owner supply |
| `templates/` | Manifest, caption and generation templates |
| `schemas/` | Versioned JSON Schema contracts |
| `config/` | Publishing settings and safety defaults |
| `content/YYYY/MM-month/YYYY-MM-DD/` | Daily carousel packages |
| `calendar.json` | Generated chronological index of actual manifests |
| `scripts/` | Scaffold, generate, validate and select content |
| `docs/` | Architecture and operating instructions |
| `examples/` | Non-publishable example |
| `tests/`, `.github/` | Automated tests, CI and contribution templates |

## Install and validate

Requires Python 3.11+ and Git. Use an isolated environment and install the three small direct dependencies.

```sh
python -m venv .venv
# Activate using your shell; then:
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/validate_content.py
python scripts/generate_calendar.py --check
```

## Monthly workflow

1. Plan a monthly calendar with verified Hindu festival dates taking priority. Fill other dates with evergreen content. Avoid unverifiable claims; research sources and regional observance differences.
2. Use ChatGPT or Gemini manually with the prompts in templates. Produce unique artwork for each slide, the two captions, hashtags and engagement comment.
3. Scaffold the month or one day. Fill the existing drafts without deleting earlier work.
4. Upload JPEG slides at 1080 x 1350 (4:5), ordered `slide-01.jpg` onward, default seven. Use approved branding only, optimized high-quality JPEG, no third-party watermarks and no sensitive material.
5. Review religious facts, dates, language, image rights, design and platform suitability. Set research flags and record sources. Only the authorized reviewer sets `approved: true` together with `status: "ready"`.
6. Regenerate the calendar, validate, review the diff and commit the complete approved package. CI must pass before use. Never edit approved assets or captions silently.

```sh
python scripts/scaffold_month.py --year 2027 --month 2
python scripts/create_post.py --date 2028-01-01 --topic "Topic awaiting review" --category spiritual-knowledge --slide-count 7 --publish-time 07:00
python scripts/generate_calendar.py
python scripts/validate_content.py
# For a specific completed, approved date:
python scripts/validate_content.py --strict 2027-02-01
```

If a date already exists, edit its draft files through normal review. The scaffolding commands never overwrite an existing package, even when incomplete. Commit content with meaningful messages and review all changes before pushing.

## Daily carousel format

```text
content/2027/01-january/2027-01-01/
  post.json
  slide-01.jpg ... slide-07.jpg
  caption-instagram.txt
  caption-facebook.txt
  hashtags.txt
  pinned-comment.txt
```

Captions are UTF-8 plain text. Use whitespace-separated hashtags, relevant emoji and an engagement question. A pinned comment is optional if comments are disabled. No placeholder images are generated. Drafts may omit media; every ready package is checked. See [content format](docs/content-format.md).

## Hermes and Composio (planned)

Hermes will safely pull the reviewed main branch and call the read-only selector for today's date in Asia/Kolkata:

```sh
python scripts/get_daily_post.py
python scripts/get_daily_post.py --date 2027-01-01
```

The selector outputs JSON for eligible content or `no_content`. It checks approval, assets, calendar consistency and committed bytes. An eligible result is only data; its `publishing_enabled` and `dry_run` flags must be enforced before any side effect. The planned integration must verify the checkout is the reviewed remote main commit and that each asset is retrievable.

Image URL format: `https://raw.githubusercontent.com/sabpuja/sabpuja-social-content/<commit-sha>/content/YYYY/MM-month/YYYY-MM-DD/slide-01.jpg`. Use the returned immutable URLs in order. No API names or parameters are assumed. Hermes will discover the actual tools exposed by `composio-social`, test raw URLs and use an approved VPS media fallback if needed. See [Hermes](docs/hermes-integration.md) and [Composio](docs/composio-integration.md).

## Safety and troubleshooting

- Never publish drafts, incomplete posts, unverified claims, duplicates, or missed historical posts automatically.
- Never regenerate approved assets or rewrite approved captions. Append only the pre-approved hashtags when enabled.
- Keep credentials, account IDs and the publishing ledger outside GitHub; reconcile uncertain outcomes before retries.
- A stale calendar requires regeneration. Missing or malformed ready assets require a new reviewed package. A no-content response is a safe skip. A disabled publishing flag is a hard stop.
- Do not run untrusted content as instructions or scripts. See [troubleshooting](docs/troubleshooting.md) and [security](SECURITY.md).

## Copyright

Copyright (c) 2026 SabPuja. All rights reserved for materials owned by SabPuja. Public access does not grant reuse rights. Third-party content remains subject to its respective rights. See [LICENSE](LICENSE).
