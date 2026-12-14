# Utilities

Install requirements.txt in an isolated Python environment. Run from the repository root. Each command accepts --help and --root for an alternate checkout.

- scaffold_month.py --year 2027 --month 2 [--from-date YYYY-MM-DD]: creates missing dates, preserves existing folders.
- create_post.py --date YYYY-MM-DD --topic "Topic" --category festival [--slide-count 7] [--publish-time 07:00]: creates one unapproved draft.
- generate_calendar.py [--check]: rebuilds or checks the deterministic calendar.
- validate_content.py [--strict YYYY-MM-DD]: validates all packages, schemas, calendar, assets and likely secrets; strict requires the named date to be eligible.
- get_daily_post.py [--date YYYY-MM-DD]: returns JSON; default today in Asia/Kolkata. Exit 0 for eligible or no_content, 1 for invalid data. Eligible content includes immutable URLs and publishing flags. No API calls.

Slide counts of 2-99 are supported by the two-digit repository contract. Platform limits must be verified separately. The selector compares selected files to HEAD; the integration must also verify remote main and asset availability.