"""Protect the evidence inventory and the README image-layout contract."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "readme_verifier", ROOT / "scripts" / "verify_readme_screenshots.py"
)
VERIFIER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFIER)


class ReadmeIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.content = (ROOT / "README.md").read_text(encoding="utf-8")

    def test_repository_links_and_layout_are_valid(self):
        self.assertEqual(VERIFIER.validate(ROOT, self.content), [])

    def test_wrong_case_is_rejected_even_on_windows(self):
        changed = self.content.replace("screenshots/Hinh_4.4_", "screenshots/hinh_4.4_")
        self.assertTrue(any("case-mismatched" in e for e in VERIFIER.validate(ROOT, changed)))

    def test_fixed_height_and_missing_caption_are_rejected(self):
        changed = self.content.replace('width="880"', 'width="880" height="500"', 1)
        changed = changed.replace("<em>", "<span>", 1).replace("</em>", "</span>", 1)
        errors = VERIFIER.validate(ROOT, changed)
        self.assertTrue(any("aspect ratio" in e for e in errors))
        self.assertTrue(any("caption" in e for e in errors))

    def test_side_by_side_images_are_rejected(self):
        changed = self.content.replace('</em>\n</p>\n\n<p align="center">', '</em>', 1)
        self.assertTrue(any("own paragraph" in e for e in VERIFIER.validate(ROOT, changed)))

    def test_missing_supplementary_image_is_rejected(self):
        changed = self.content.replace('screenshots/Hinh_4.15.1_AuditPDF_Trang_1.png', '')
        self.assertTrue(any("evidence index" in e for e in VERIFIER.validate(ROOT, changed)))

    def test_header_logo_size_and_introduction_are_protected(self):
        changed = self.content.replace('width="260"', 'width="190"', 1)
        changed = changed.replace('Automated Software-Defined Network Defense & Security Monitoring Platform', '')
        errors = VERIFIER.validate(ROOT, changed)
        self.assertTrue(any("Logo width" in e for e in errors))
        self.assertTrue(any("introduction" in e for e in errors))
        missing_width = self.content.replace(' width="260"', '', 1)
        self.assertTrue(any("Logo width" in e for e in VERIFIER.validate(ROOT, missing_width)))

    def test_broken_documentation_link_is_rejected(self):
        changed = self.content + '\n[Missing](docs/does-not-exist.md)\n'
        self.assertTrue(any("case-mismatched" in e for e in VERIFIER.validate(ROOT, changed)))
