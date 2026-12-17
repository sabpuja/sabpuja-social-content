"""Shared, fail-closed content contract."""
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import calendar
import json
import re
import subprocess

from jsonschema import Draft202012Validator, FormatChecker
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
REPO = "sabpuja/sabpuja-social-content"
TZ = ZoneInfo("Asia/Kolkata")
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december")
TEXT_FILES = ("caption-instagram.txt", "caption-facebook.txt", "hashtags.txt", "pinned-comment.txt")


class Invalid(ValueError):
    pass


def read_json(path):
    def unique(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise Invalid(f"{path}: duplicate JSON key {k}")
            result[k] = v
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def schema_check(root, name, value):
    schema = read_json(root / "schemas" / f"{name}.schema.json")
    Draft202012Validator.check_schema(schema)
    errors = sorted(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(value), key=lambda e: str(e.path))
    if errors:
        raise Invalid(f"{name}: " + "; ".join(f"{'.'.join(map(str, e.path)) or 'root'}: {e.message}" for e in errors))


def settings(root):
    result = read_json(root / "config/publishing-settings.json")
    schema_check(root, "settings", result)
    return result


def iso_date(value):
    d = date.fromisoformat(value)
    if d.isoformat() != value:
        raise Invalid("Date must be YYYY-MM-DD")
    return d


def package_path(root, d):
    return root / "content" / f"{d.year:04d}" / f"{d.month:02d}-{MONTHS[d.month-1]}" / d.isoformat()


def safe_file(root, path):
    root = root.resolve()
    if not path.absolute().is_relative_to(root):
        raise Invalid(f"Outside repository: {path}")
    current = root
    for part in path.absolute().relative_to(root).parts:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise Invalid(f"Symlink or junction forbidden: {current}")
    if not path.resolve().is_relative_to(root):
        raise Invalid(f"Outside repository: {path}")
    if path.exists() and not path.is_file():
        raise Invalid(f"Not a regular file: {path}")
    return path


def media_names(n):
    if not 2 <= n <= 99:
        raise Invalid("Slide count must be between 2 and 99")
    return [f"slide-{i:02d}.jpg" for i in range(1, n + 1)]


def eligible(post):
    return post["approved"] is True and post["status"] == "ready"


def validate_post(root, manifest, *, example=False, strict=False):
    p = read_json(safe_file(root, manifest))
    schema_check(root, "post", p)
    d = iso_date(p["publish_date"])
    if p["post_id"] != f"sabpuja-{d.isoformat()}":
        raise Invalid(f"{manifest}: post_id/date mismatch")
    if not example and manifest != package_path(root, d) / "post.json":
        raise Invalid(f"{manifest}: incorrect date directory")
    media = p["media"]
    expected = media_names(media["slide_count"])
    if media["slides"] != expected:
        raise Invalid(f"{manifest}: slides must match ordered names and count")
    ready = eligible(p)
    if strict and not ready:
        raise Invalid(f"{manifest}: not approved and ready")
    if ready and not any(v["enabled"] for v in p["platforms"].values()):
        raise Invalid(f"{manifest}: no enabled platforms")
    if ready and not p["research"]["sources"]:
        # Source-free original reflection, explicitly reviewed and identified in research notes.
        notes_path = safe_file(root, manifest.parent / "research-notes.json")
        if not (p["research"].get("original_reflection") is True
                and p["category"] == "spiritual-knowledge"
                and not p["research"]["festival_date_verified"]
                and notes_path.is_file()):
            raise Invalid(f"{manifest}: ready posts require documented research sources")
        notes = read_json(notes_path)
        if notes.get("sources") != [] or notes.get("calendar_verified") is not False or not notes.get("fact_check_scope"):
            raise Invalid(f"{manifest}: original reflection requires explicit review notes")
    for name in TEXT_FILES:
        f = safe_file(root, manifest.parent / name)
        required = name != "pinned-comment.txt" or any(v["enabled"] and v["comment_enabled"] for v in p["platforms"].values())
        if not f.is_file():
            if ready and required:
                raise Invalid(f"{manifest}: missing {name}")
            continue
        value = f.read_text(encoding="utf-8")
        if ready and required and not value.strip():
            raise Invalid(f"{manifest}: empty {name}")
        if name == "hashtags.txt" and value.strip() and not all(re.fullmatch(r"#[\w]+", tag) for tag in value.split()):
            raise Invalid(f"{manifest}: hashtags must be whitespace-separated #tags")
        if "\x00" in value:
            raise Invalid(f"{manifest}: NUL in text")
    actual = {f.name for f in manifest.parent.glob("slide-*")}
    if actual - set(expected):
        raise Invalid(f"{manifest}: unexpected slide files: {sorted(actual - set(expected))}")
    for name in expected:
        f = safe_file(root, manifest.parent / name)
        if not f.is_file():
            if ready:
                raise Invalid(f"{manifest}: missing image {name}")
            continue
        try:
            with Image.open(f) as img:
                if img.format != "JPEG" or img.size != (media["width"], media["height"]):
                    raise Invalid(f"{f}: expected JPEG {media['width']} x {media['height']}")
                img.verify()
            with Image.open(f) as img:
                img.load()
        except (OSError, Image.DecompressionBombError) as exc:
            raise Invalid(f"{f}: invalid image ({exc})") from exc
    return p


def manifest_paths(root):
    content = root / "content"
    for path in sorted(content.rglob("post.json")):
        yield safe_file(root, path)


def build_calendar(root):
    cfg = settings(root)
    entries, ids, dates = [], set(), set()
    for path in manifest_paths(root):
        p = validate_post(root, path)
        post_id, day = p["post_id"], p["publish_date"]
        if post_id in ids or day in dates:
            raise Invalid(f"Duplicate post ID or daily slot: {post_id}, {day}")
        ids.add(post_id)
        dates.add(day)
        entries.append(dict(post_id=post_id, date=day, time=p["publish_time"], title=p["title"], category=p["category"], manifest=path.relative_to(root).as_posix(), status=p["status"], approved=p["approved"]))
    entries.sort(key=lambda p: (p["date"], p["time"], p["post_id"]))
    result = dict(schema_version="1.0", brand="SabPuja", timezone="Asia/Kolkata", default_publish_time=cfg["default_publish_time"], publishing_frequency="daily", posts_per_day=1, entries=entries)
    schema_check(root, "calendar", result)
    return result


def validate_calendar(root):
    actual = read_json(safe_file(root, root / "calendar.json"))
    schema_check(root, "calendar", actual)
    ids = [e["post_id"] for e in actual["entries"]]
    dates = [e["date"] for e in actual["entries"]]
    if len(ids) != len(set(ids)) or len(dates) != len(set(dates)):
        raise Invalid("Duplicate calendar post ID or date")
    if actual != build_calendar(root):
        raise Invalid("Stale/inconsistent calendar; run generate_calendar.py")
    return actual


def scaffold(root, d, topic=None, category=None, slide_count=None, publish_time=None):
    cfg = settings(root)
    folder = package_path(root, d)
    manifest = folder / "post.json"
    # No overwrite flag is supplied by design; existing packages are always preserved.
    safe_file(root, manifest)
    if folder.exists():
        raise Invalid(f"Package already exists; preserved: {folder}")
    p = read_json(root / "templates/post.template.json")
    count = cfg["default_slide_count"] if slide_count is None else slide_count
    p.update(post_id=f"sabpuja-{d.isoformat()}", publish_date=d.isoformat(), publish_time=publish_time or cfg["default_publish_time"], title=topic or "Unassigned draft", category=category or "spiritual-knowledge", status="draft", approved=False)
    p["media"].update(slide_count=count, slides=media_names(count))
    schema_check(root, "post", p)
    folder.mkdir(parents=True, exist_ok=False)
    for name in TEXT_FILES:
        (folder / name).write_text("", encoding="utf-8")
    write_json(manifest, p)
    return folder


def git_bytes(root, *args):
    proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)
    if proc.returncode:
        raise Invalid("Git verification failed: " + proc.stderr.decode(errors="replace").strip())
    return proc.stdout


def committed_sha(root, paths):
    sha = git_bytes(root, "rev-parse", "HEAD").decode().strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Invalid("Invalid Git commit SHA")
    for path in paths:
        rel = path.relative_to(root).as_posix()
        if git_bytes(root, "show", f"{sha}:{rel}") != path.read_bytes():
            raise Invalid(f"Uncommitted content differs from approved commit: {rel}")
    return sha
