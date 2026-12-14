"""Scaffold calendar days, preserving every existing package."""
import argparse
from calendar import monthrange
from datetime import date
from pathlib import Path
from common import ROOT, Invalid, iso_date, package_path, scaffold

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--month", type=int, required=True)
    p.add_argument("--from-date", help="Optional inclusive YYYY-MM-DD within the month")
    p.add_argument("--root", type=Path, default=ROOT)
    a = p.parse_args()
    try:
        last = monthrange(a.year, a.month)[1]
        first = iso_date(a.from_date) if a.from_date else date(a.year, a.month, 1)
        if (first.year, first.month) != (a.year, a.month):
            raise Invalid("--from-date must be within the requested month")
        created = skipped = 0
        for i in range(first.day, last + 1):
            d = date(a.year, a.month, i)
            if package_path(a.root.resolve(), d).exists():
                skipped += 1
                continue
            scaffold(a.root.resolve(), d)
            created += 1
        print(f"Created {created} draft packages; preserved {skipped} existing packages")
    except (ValueError, OSError) as exc:
        p.exit(1, f"Error: {exc}\n")

if __name__ == "__main__":
    main()
