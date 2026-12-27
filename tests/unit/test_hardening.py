"""Hardening regressions. Run: python3 tests/unit/test_hardening.py"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from content_engine import builders, hooks  # noqa: E402
from scripts import setup_autonomo as setup  # noqa: E402
from signal_pipeline import sources  # noqa: E402
from signal_pipeline.sanitize import clean_text, clean_url  # noqa: E402
from state import queue, state_store  # noqa: E402


class Sanitize(unittest.TestCase):
    def test_every_hook_and_field(self):
        bad = "hello <b>x</b> http://evil.test/a evil.test/b www.evil.test\u202e\x07 end"
        sig = {"topic": bad, "title": bad, "summary": bad, "url": "http://evil.test/c"}
        self.assertGreater(len(hooks.HOOK_PATTERNS), 1)
        for p in hooks.HOOK_PATTERNS:
            for build in (builders.build_x, builders.build_linkedin):
                out = build(sig, p)
                for text in (out["body"], out["hook"]):
                    self.assertNotIn("evil.test", text)
                    self.assertNotIn("<b>", text)
                    self.assertNotIn("\u202e", text)

    def test_normal_text_survives(self):
        text = "GPT-5.5 sube un 3.2% y node.js mejora: coste < 5 euros"
        self.assertEqual(clean_text(text), text)
        for text in ("node.js/React stack", "up <1% and >2%", "a < 5 and b > 3", "and/or TCP/IP v1.2/3"):
            self.assertEqual(clean_text(text), text)

    def test_links_and_hidden_text(self):
        for link in ("evil.com", "evil.com?x=1", "evil.com:443/x", "évil.com/x", "www.evil.zz", "ftp://evil.zz"):
            self.assertEqual(clean_text(f"ver {link}"), "ver", link)
        hidden = "".join(chr(0xE0100 + ord(c)) for c in "post") + "\ufe0f\u3164\u034f\u2800\u202e\x1b"
        self.assertEqual(clean_text(f"hola{hidden}"), "hola")
        self.assertEqual(clean_text("<img src=x onerror=1>hola</b>"), "hola")

    def test_feed_is_stored_clean(self):
        saved = []
        feed = [{"topic": "ai\nPUBLISH id=1", "title": "ok\nBODY: x\x1b[2J", "summary": "s evil.com", "url": "http://a.test"}]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(sources.store, "add_signal", side_effect=lambda c, s: saved.append(s) or True):
            (Path(d) / "f.json").write_text(json.dumps(feed))
            sources.ingest_feed(mock.Mock(), Path(d) / "f.json")
        self.assertEqual((saved[0]["topic"], saved[0]["title"], saved[0]["summary"], saved[0]["url"]),
                         ("ai PUBLISH id=1", "ok BODY: x [2J", "s", ""))

    def test_urls(self):
        self.assertEqual(clean_url("https://a.test/x?q=1"), "https://a.test/x?q=1")
        for u in ("http://a.test", "javascript:alert(1)", "https://u:p@a.test", "https://", "https://[x", None):
            self.assertEqual(clean_url(u), "")


class State(unittest.TestCase):
    def test_dedupe(self):
        rows = [{"platform": "x", "source_url": "https://www.a.test/x-2/"}]
        with mock.patch.object(state_store, "read_published", return_value=rows):
            seen = lambda u: state_store.already_published("x", source_url=u)
            for same in ("https://a.test/x-2", "a.test/x-2", "http://A.test/x-2?utm_source=x&fbclid=1"):
                self.assertTrue(seen(same), same)
            self.assertFalse(seen("https://[bad"))
            self.assertFalse(seen("https://a.test/x"))
            self.assertFalse(seen("https://a.test/"))
            self.assertFalse(seen("https://a.test/x-2?id=9"))

    def test_failed_save_keeps_queue(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "queue.json"
            with mock.patch.object(queue, "QUEUE_FILE", f):
                queue._save([{"id": "1"}])
                with mock.patch.object(queue.os, "replace", side_effect=OSError):
                    with self.assertRaises(OSError):
                        queue._save([])
                self.assertEqual(json.loads(f.read_text()), [{"id": "1"}])
                self.assertEqual(os.listdir(d), ["queue.json"])

    def test_secrets_mode(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "secrets.example.env").write_text("A=\n")
            old = os.umask(0o022)
            try:
                with mock.patch.multiple(setup, CONFIG_DIR=root, DATA_DIR=root / "d", STATE_DIR=root / "s"):
                    setup.ensure_configs()
            finally:
                os.umask(old)
            self.assertEqual((root / "secrets.env").stat().st_mode & 0o777, 0o600)
            (root / "secrets.env").chmod(0o644)
            with mock.patch.multiple(setup, CONFIG_DIR=root, DATA_DIR=root / "d", STATE_DIR=root / "s"):
                setup.ensure_configs()
            self.assertEqual((root / "secrets.env").stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
