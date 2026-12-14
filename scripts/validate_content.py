"""Validate all tracked content, schemas, calendar, and likely credential leaks."""
import argparse
from pathlib import Path
import re
from common import ROOT, Invalid, read_json, schema_check, validate_calendar, validate_post, settings, git_bytes, safe_file

SECRET = re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{30,}|EA[A-Za-z0-9]{35,}|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|AKIA[A-Z0-9]{16})")
ASSIGNMENT = re.compile(r'(?im)^\s*["\']?(?:api[_-]?key|access[_-]?token|client[_-]?secret|password|account[_-]?id|instagram[_-]?account[_-]?id|facebook[_-]?page[_-]?id)["\']?\s*[:=]\s*["\']?[A-Za-z0-9_+./=-]{8,}')
FORBIDDEN = re.compile(r"(?i)(?:^|/)(?:\.env(?:\..*)?|private|secrets|logs|analytics|id_rsa[^/]*|id_ed25519[^/]*)(?:/|$)|\.(?:pem|key|p12|pfx|sqlite3?|db|log)$|(?:credentials|secrets|token|account-id|analytics|customer)[^/]*\.json$")

def scan(root):
    files = git_bytes(root, "ls-files", "--cached", "--others", "--exclude-standard", "-z").decode("utf-8").split("\x00")
    for rel in sorted(set(files) - {""}):
        path = safe_file(root, root / rel)
        if FORBIDDEN.search(rel):
            raise Invalid(f"Forbidden sensitive file: {rel}")
        if path.suffix.lower() in {".txt", ".md", ".json", ".yaml", ".yml", ".py", ".csv", ".ini", ".toml", ".cfg", ".sh", ".ps1"} and path.exists():
            contents = path.read_text(encoding="utf-8")
            if SECRET.search(contents) or ASSIGNMENT.search(contents):
                raise Invalid(f"Likely credential or private account identifier in {rel}")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--strict", metavar="DATE", help="Require a specific date to be publish-ready")
    p.add_argument("--skip-secret-scan", action="store_true", help="For isolated fixture tests only")
    a = p.parse_args()
    root = a.root.resolve()
    try:
        cfg = settings(root)
        for path in root.rglob("*.json"):
            if not any(part in {".git", ".venv", "__pycache__"} for part in path.relative_to(root).parts):
                read_json(safe_file(root, path))
        schema_check(root, "post", read_json(root / "templates/post.template.json"))
        validate_post(root, root / "examples/sample-carousel/post.json", example=True)
        result = validate_calendar(root)
        entry_template = read_json(root / "templates/calendar-entry.template.json")
        schema_check(root, "calendar", dict(result, entries=[entry_template]))
        if a.strict:
            from common import iso_date, package_path
            validate_post(root, package_path(root, iso_date(a.strict)) / "post.json", strict=True)
        if not a.skip_secret_scan:
            scan(root)
        count = sum(e["status"] == "ready" and e["approved"] for e in result["entries"])
        print(f"Validation passed: {len(result['entries'])} manifests, {count} ready, live={cfg['publishing']['enabled']}, dry_run={cfg['publishing']['dry_run']}")
    except (ValueError, OSError) as exc:
        p.exit(1, f"Error: {exc}\n")

if __name__ == "__main__":
    main()
