import copy
from datetime import date
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from common import (Invalid, build_calendar, validate_calendar, validate_post, scaffold,
                    read_json, write_json, iso_date, package_path, schema_check)
from get_daily_post import daily
from validate_content import scan


class ContentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        for folder in ("schemas", "templates", "config"):
            shutil.copytree(ROOT / folder, self.root / folder)
        settings_path = self.root / "config/publishing-settings.json"
        cfg = read_json(settings_path)
        cfg["publishing"].update(enabled=False, dry_run=True)
        write_json(settings_path, cfg)
        (self.root / "content").mkdir()
        self.day = date(2027, 1, 1)
        self.folder = scaffold(self.root, self.day, "Reviewed fixture", slide_count=2)
        self.manifest = self.folder / "post.json"
        self.save_calendar()

    def save_calendar(self):
        write_json(self.root / "calendar.json", build_calendar(self.root))

    def ready(self, assets=True):
        post = read_json(self.manifest)
        post.update(status="ready", approved=True)
        post["research"].update(sources=["Test fixture source"], fact_checked=True)
        write_json(self.manifest, post)
        for n in ("caption-instagram.txt", "caption-facebook.txt", "pinned-comment.txt"):
            (self.folder / n).write_text("Fixture text\n", encoding="utf-8", newline="\n")
        (self.folder / "hashtags.txt").write_text("#Fixture\n", encoding="utf-8", newline="\n")
        if assets:
            for n in post["media"]["slides"]:
                Image.new("RGB", (1080, 1350)).save(self.folder / n, "JPEG")
        return post

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def init_git(self):
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / ".gitattributes").write_text("* text=auto eol=lf\n*.jpg binary\n")
        self.git("add", ".")
        self.git("commit", "-m", "Test fixture")

    def test_draft_missing_images_allowed(self):
        self.assertFalse(validate_post(self.root, self.manifest)["approved"])

    def test_draft_never_selected(self):
        self.assertEqual(daily(self.root, self.day.isoformat())["status"], "no_content")
        with self.assertRaises(Invalid):
            validate_post(self.root, self.manifest, strict=True)

    def test_missing_date(self):
        self.assertEqual(daily(self.root, "2027-01-02")["status"], "no_content")

    def test_ready_missing_images_rejected(self):
        self.ready(assets=False)
        with self.assertRaisesRegex(Invalid, "missing image"):
            validate_post(self.root, self.manifest)

    def test_ready_invalid_dimensions_rejected(self):
        self.ready()
        Image.new("RGB", (100, 100)).save(self.folder / "slide-02.jpg", "JPEG")
        with self.assertRaisesRegex(Invalid, "expected JPEG"):
            validate_post(self.root, self.manifest)

    def test_non_jpeg_rejected(self):
        self.ready()
        Image.new("RGB", (1080, 1350)).save(self.folder / "slide-02.jpg", "PNG")
        with self.assertRaisesRegex(Invalid, "expected JPEG"):
            validate_post(self.root, self.manifest)

    def test_order_rejected(self):
        p = read_json(self.manifest)
        p["media"]["slides"].reverse()
        write_json(self.manifest, p)
        with self.assertRaisesRegex(Invalid, "ordered"):
            validate_post(self.root, self.manifest)

    def test_traversal_rejected(self):
        p = read_json(self.manifest)
        p["platforms"]["instagram"]["caption_file"] = "../../secret.txt"
        write_json(self.manifest, p)
        with self.assertRaises(Invalid):
            validate_post(self.root, self.manifest)

    def test_timezone_rejected(self):
        p = read_json(self.manifest)
        p["timezone"] = "UTC"
        write_json(self.manifest, p)
        with self.assertRaises(Invalid):
            validate_post(self.root, self.manifest)

    def test_false_approval_rejected(self):
        p = read_json(self.manifest)
        p["status"] = "ready"
        write_json(self.manifest, p)
        with self.assertRaises(Invalid):
            validate_post(self.root, self.manifest)

    def test_festival_verification_required(self):
        p = self.ready()
        p["category"] = "festival"
        write_json(self.manifest, p)
        with self.assertRaises(Invalid):
            validate_post(self.root, self.manifest)

    def test_source_free_reflection_requires_review(self):
        post = self.ready()
        post["research"]["sources"] = []
        write_json(self.manifest, post)
        with self.assertRaisesRegex(Invalid, "research sources"):
            validate_post(self.root, self.manifest)
        post["research"]["original_reflection"] = True
        write_json(self.manifest, post)
        with self.assertRaises(Invalid):
            validate_post(self.root, self.manifest)
        write_json(self.folder / "research-notes.json", {"sources": [], "calendar_verified": False, "fact_check_scope": "Original reflection; no factual claims."})
        self.assertTrue(validate_post(self.root, self.manifest)["approved"])
        post["category"] = "festival"
        write_json(self.manifest, post)
        with self.assertRaises(Invalid):
            validate_post(self.root, self.manifest)

    def test_duplicate_calendar_rejected(self):
        c = read_json(self.root / "calendar.json")
        duplicate = copy.deepcopy(c["entries"][0])
        duplicate["title"] = "Second copy"
        c["entries"].append(duplicate)
        write_json(self.root / "calendar.json", c)
        with self.assertRaisesRegex(Invalid, "Duplicate"):
            validate_calendar(self.root)

    def test_duplicate_manifest_rejected(self):
        alternate = self.root / "content" / "duplicate"
        alternate.mkdir()
        shutil.copy(self.manifest, alternate / "post.json")
        with self.assertRaises(Invalid):
            build_calendar(self.root)

    def test_stale_calendar_rejected(self):
        scaffold(self.root, date(2027, 1, 2))
        with self.assertRaisesRegex(Invalid, "Stale"):
            validate_calendar(self.root)

    def test_scaffold_never_overwrites_approved(self):
        self.ready()
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        with self.assertRaisesRegex(Invalid, "already exists"):
            scaffold(self.root, self.day, "Replacement")
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.folder.iterdir()})

    def test_month_scaffold_leap_and_preservation(self):
        script = ROOT / "scripts/scaffold_month.py"
        result = subprocess.run([sys.executable, str(script), "--root", str(self.root),
                                 "--year", "2028", "--month", "2"], capture_output=True, check=True)
        self.assertIn(b"Created 29", result.stdout)
        self.assertTrue((package_path(self.root, date(2028, 2, 29)) / "post.json").is_file())
        result = subprocess.run([sys.executable, str(script), "--root", str(self.root),
                                 "--year", "2028", "--month", "2"], capture_output=True, check=True)
        self.assertIn(b"preserved 29", result.stdout)

    def test_ready_retrieval_immutable_and_disabled(self):
        self.ready()
        self.save_calendar()
        self.init_git()
        result = daily(self.root, self.day.isoformat())
        self.assertEqual(result["status"], "eligible")
        self.assertEqual(result["enabled_platforms"], ["instagram", "facebook"])
        self.assertFalse(result["publishing_enabled"])
        self.assertTrue(result["dry_run"])
        self.assertRegex(result["git_commit_sha"], r"^[0-9a-f]{40}$")
        self.assertEqual(len(result["image_urls"]), 2)
        self.assertIn("/" + result["git_commit_sha"] + "/", result["image_urls"][0])
        self.assertTrue(result["image_urls"][1].endswith("/slide-02.jpg"))
        (self.folder / "caption-instagram.txt").write_text("Altered text")
        with self.assertRaisesRegex(Invalid, "Uncommitted"):
            daily(self.root, self.day.isoformat())

    def test_secret_scan_rejects_token(self):
        self.init_git()
        (self.root / "leak.txt").write_text("gh" + "p_" + "a" * 36)
        with self.assertRaisesRegex(Invalid, "Likely credential"):
            scan(self.root)

    def test_malformed_iso_date(self):
        with self.assertRaises(ValueError):
            iso_date("20270101")

    def test_optional_comment(self):
        p = self.ready()
        p["platforms"]["instagram"]["comment_enabled"] = False
        write_json(self.manifest, p)
        (self.folder / "pinned-comment.txt").unlink()
        validate_post(self.root, self.manifest)


if __name__ == "__main__":
    unittest.main()
