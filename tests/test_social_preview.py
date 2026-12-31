from html.parser import HTMLParser
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://akashsinghpanwar.github.io/asof-guard/"


class Metadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.canonical = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta" and ("property" in attrs or "name" in attrs):
            key = attrs.get("property", attrs.get("name"))
            self.meta.setdefault(key, []).append(attrs.get("content"))
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical.append(attrs.get("href"))


class ShareMetadataTests(unittest.TestCase):
    def test_public_pages_share_same_valid_og_png(self):
        raw = (ROOT / "docs/social-preview.png").read_bytes()
        self.assertLess(len(raw), 1_000_000)
        self.assertEqual(raw[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(raw[12:16], b"IHDR")
        width, height = struct.unpack(">II", raw[16:24])
        self.assertEqual((width, height), (1280, 640))
        for name, url in (("index.html", BASE), ("memory.html", BASE + "memory.html")):
            with self.subTest(name=name):
                meta = Metadata()
                meta.feed((ROOT / "docs" / name).read_text())
                self.assertEqual(meta.canonical, [url])
                self.assertEqual(meta.meta["og:url"], [url])
                self.assertEqual(meta.meta["og:image"], [BASE + "social-preview.png"])
                self.assertEqual(meta.meta["og:image:width"], [str(width)])
                self.assertEqual(meta.meta["og:image:height"], [str(height)])
                self.assertEqual(meta.meta["twitter:card"], ["summary_large_image"])
                self.assertIn("Synthetic example", meta.meta["og:image:alt"][0])
                self.assertEqual(len(meta.meta["og:title"]), 1)
                self.assertEqual(len(meta.meta["og:description"]), 1)
