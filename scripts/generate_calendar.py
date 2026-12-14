"""Generate a deterministic calendar from real manifests; --check never writes."""
import argparse
from pathlib import Path
from common import ROOT, build_calendar, validate_calendar, write_json

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    root = a.root.resolve()
    try:
        result = validate_calendar(root) if a.check else build_calendar(root)
        if not a.check:
            from common import safe_file
            write_json(safe_file(root, root / "calendar.json"), result)
        print(f"Calendar verified: {len(result['entries'])} entries")
    except (ValueError, OSError) as exc:
        p.exit(1, f"Error: {exc}\n")

if __name__ == "__main__":
    main()
