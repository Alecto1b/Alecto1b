from __future__ import annotations

from datetime import date
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts.switch_theme import load_manifest, resolve_theme_id, sync_profile_readme

REPO_ROOT = Path(__file__).resolve().parent.parent


class SeasonalThemeScheduleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.manifest = load_manifest(REPO_ROOT / "themes" / "manifest.json")

    def test_three_year_schedule_boundaries_2026_to_2029(self) -> None:
        cases = [
            (date(2026, 12, 1), "christmas"),
            (date(2026, 12, 9), "christmas"),
            (date(2026, 12, 25), "christmas"),
            (date(2026, 12, 26), "new-year"),
            (date(2026, 12, 31), "new-year"),
            (date(2027, 1, 1), "new-year"),
            (date(2027, 1, 7), "new-year"),
            (date(2027, 1, 8), "default"),
            (date(2027, 2, 1), "valentine"),
            (date(2027, 2, 14), "valentine"),
            (date(2027, 2, 15), "default"),
            (date(2027, 3, 1), "spring"),
            (date(2027, 5, 31), "spring"),
            (date(2027, 6, 1), "summer"),
            (date(2027, 8, 31), "summer"),
            (date(2027, 9, 1), "default"),
            (date(2027, 10, 1), "halloween"),
            (date(2027, 10, 31), "halloween"),
            (date(2027, 11, 1), "default"),
            (date(2028, 2, 29), "default"),
            (date(2028, 12, 26), "new-year"),
            (date(2029, 1, 7), "new-year"),
            (date(2029, 10, 31), "halloween"),
            (date(2029, 12, 25), "christmas"),
        ]
        for target, expected in cases:
            with self.subTest(target=target.isoformat()):
                self.assertEqual(resolve_theme_id(self.manifest, target), expected)

    def test_no_spam_when_theme_unchanged_and_keepalive_fires_after_45_days(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_repo = Path(tmp)
            shutil.copytree(REPO_ROOT / "themes", tmp_repo / "themes")

            first = sync_profile_readme(tmp_repo, date(2027, 3, 1), days_since_commit=0)
            self.assertTrue(first.changed)
            self.assertEqual(first.theme_id, "spring")
            self.assertEqual(first.reason, "theme-switch")

            second = sync_profile_readme(tmp_repo, date(2027, 3, 20), days_since_commit=19)
            self.assertFalse(second.changed)
            self.assertEqual(second.reason, "unchanged")

            keepalive = sync_profile_readme(tmp_repo, date(2027, 4, 15), days_since_commit=45)
            self.assertTrue(keepalive.changed)
            self.assertEqual(keepalive.theme_id, "spring")
            self.assertEqual(keepalive.reason, "keepalive")

    def test_optional_christmas_assets_only_appear_when_present_in_theme_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_repo = Path(tmp)
            shutil.copytree(REPO_ROOT / "themes", tmp_repo / "themes")

            sync_profile_readme(tmp_repo, date(2026, 12, 9), days_since_commit=0)
            xmas_readme = (tmp_repo / "README.md").read_text(encoding="utf-8")
            self.assertIn("./themes/christmas/divider.gif", xmas_readme)
            self.assertIn("./themes/christmas/klein-chibi.svg", xmas_readme)

            sync_profile_readme(tmp_repo, date(2027, 10, 15), days_since_commit=0)
            halloween_readme = (tmp_repo / "README.md").read_text(encoding="utf-8")
            self.assertIn("### Sefirah Castle", halloween_readme)
            self.assertIn("./themes/halloween/header.svg", halloween_readme)
            self.assertIn("./themes/halloween/divider.svg", halloween_readme)
            self.assertIn("./themes/halloween/klein-chibi.svg", halloween_readme)

            (tmp_repo / "themes" / "halloween" / "klein-chibi.svg").unlink()
            sync_profile_readme(tmp_repo, date(2027, 10, 16), days_since_commit=0)
            stripped_readme = (tmp_repo / "README.md").read_text(encoding="utf-8")
            self.assertNotIn("klein-chibi.svg", stripped_readme)


if __name__ == "__main__":
    unittest.main()
