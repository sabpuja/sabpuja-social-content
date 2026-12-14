"""Read an eligible package. This utility never publishes."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from common import ROOT, TZ, REPO, TEXT_FILES, Invalid, iso_date, settings, validate_calendar, validate_post, committed_sha, safe_file

def daily(root, day):
    cfg = settings(root)
    calendar = validate_calendar(root)
    entry = next((e for e in calendar["entries"] if e["date"] == day and e["approved"] is True and e["status"] == "ready"), None)
    if entry is None:
        return {"status": "no_content", "date": day, "reason": "No approved ready carousel"}
    manifest = root / entry["manifest"]
    p = validate_post(root, manifest, strict=True)
    folder = manifest.parent
    enabled = [k for k, v in p["platforms"].items() if v["enabled"] and cfg["platforms"][k]]
    if not enabled:
        return {"status": "no_content", "date": day, "reason": "No enabled platforms"}
    files = [manifest, root / "calendar.json", root / "config/publishing-settings.json"] + [folder / n for n in TEXT_FILES if (folder / n).exists()] + [folder / n for n in p["media"]["slides"]]
    sha = committed_sha(root, files)
    base = f"https://raw.githubusercontent.com/{REPO}/{sha}/"
    def raw_text(name):
        path = safe_file(root, folder / name)
        return path.read_text(encoding="utf-8") if path.exists() else ""
    return {"status": "eligible", "post_id": p["post_id"], "topic": p["title"], "date": day, "scheduled_publish_time": p["publish_time"], "timezone": p["timezone"], "image_urls": [base + (folder / n).relative_to(root).as_posix() for n in p["media"]["slides"]], "instagram_caption": raw_text("caption-instagram.txt"), "facebook_caption": raw_text("caption-facebook.txt"), "hashtags": raw_text("hashtags.txt"), "pinned_comment": raw_text("pinned-comment.txt"), "enabled_platforms": enabled, "platform_settings": {k: p["platforms"][k] for k in enabled}, "approved": True, "manifest_status": p["status"], "git_commit_sha": sha, "publishing_enabled": cfg["publishing"]["enabled"], "dry_run": cfg["publishing"]["dry_run"]}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--date", default=datetime.now(TZ).date().isoformat())
    p.add_argument("--root", type=Path, default=ROOT)
    a = p.parse_args()
    try:
        result = daily(a.root.resolve(), iso_date(a.date).isoformat())
        print(json.dumps(result, ensure_ascii=True))
    except (ValueError, OSError) as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
