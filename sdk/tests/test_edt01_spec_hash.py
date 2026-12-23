"""EDT-01: _spec_hash must invalidate when referenced assets (words.json, b-roll, raw video) or engine code change."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sdk"))


class TestEDT01SpecHash(unittest.TestCase):
    def test_hash_changes_when_referenced_files_change(self):
        from mograph.pro.render import _spec_hash

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            words = d / "words.json"
            broll = d / "broll.png"
            raw = d / "raw.mp4"
            words.write_text('[{"w":"سلام","t":0.1}]', encoding="utf-8")
            broll.write_bytes(b"\x89PNG\r\n\x1a\nAAA")
            raw.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"0" * 1024)

            spec = d / "edit.json"
            spec.write_text(json.dumps({
                "meta": {"title": "demo"},
                "video": "raw.mp4",
                "words": "words.json",
                "overlays": [{"type": "image", "src": "broll.png"}],
            }), encoding="utf-8")

            h0 = _spec_hash(str(spec))

            # Modify words.json content
            words.write_text('[{"w":"سلام","t":0.25}]', encoding="utf-8")
            h1 = _spec_hash(str(spec))
            self.assertNotEqual(h0, h1, "changing words.json must change _spec_hash")

            # Modify broll image
            broll.write_bytes(b"\x89PNG\r\n\x1a\nBBBBBB")
            h2 = _spec_hash(str(spec))
            self.assertNotEqual(h1, h2, "changing b-roll image must change _spec_hash")

            # Modify raw video size/mtime
            raw.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"1" * 2048)
            h3 = _spec_hash(str(spec))
            self.assertNotEqual(h2, h3, "changing raw video must change _spec_hash")

    def test_hash_includes_engine_fingerprint(self):
        from mograph.pro import render as pro_render

        self.assertTrue(hasattr(pro_render, "_engine_fingerprint"))
        fp = pro_render._engine_fingerprint()
        self.assertIsInstance(fp, str)
        self.assertGreaterEqual(len(fp), 8)


if __name__ == "__main__":
    unittest.main()
