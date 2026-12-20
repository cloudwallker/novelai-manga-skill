"""Synthetic fixtures for the local compositor. Run with unittest discovery."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from manga_layout import layouts, template_boxes
from manga_story import SPREADS
from render_manga import run, select_pages


class Pages(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "out"
        for n in range(9):
            with Image.new("RGBA", (64, 64), (35 + 21*n, 70, 106)) as source:
                source.putpixel((0, 0), (0, 0, 0, 0))
                source.save(self.root / f"p{n}.png")

    def render(self, page, order="ltr", **options):
        spec = self.root / "page.json"
        spec.write_text(json.dumps({"reading_order": order, "pages": [page]}), encoding="utf-8")
        return run(spec, strict=True, output_dir=self.out, **options)

    def test_output_cannot_alias_source_in_either_order(self):
        import hashlib
        import os
        from check_pages import Audit

        path = self.root / "p0.png"
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for source_first in (True, False):
            audit = Audit()
            audit.image("first", self.root, path.name, [64, 64], digest, source=source_first)
            audit.image("second", self.root, path.name, [64, 64], digest, source=not source_first)
            self.assertEqual(audit.errors, 1)
        alias = self.root / "alias.png"
        try:
            os.link(path, alias)
        except OSError:
            self.skipTest("This volume does not support hard links")
        audit = Audit()
        audit.image("page", self.root, alias.name, [64, 64])
        audit.image("panel", self.root, path.name, [64, 64], digest, source=True)
        self.assertEqual(audit.errors, 1)

    def test_presets(self):
        presets = layouts()
        self.assertEqual(len({x["id"] for x in presets}), 44)
        for spec in presets:
            key = spec["id"]
            page = {
                "layout": key,
                "page_size": [640 if key in SPREADS else 320, 454],
                "expected_panels": spec["count"],
                "panels": [{"source": f"p{i}.png"} for i in range(spec["count"])],
                "layers": [{"source": f"p{i+6}.png"} for i in range(spec.get("layer_count", 0))]
            }
            if key == "T1":
                page["layers"] = [{"source": "p8.png", "box": [80, 100, 250, 270]}]
            for order in ("ltr", "rtl"):
                with self.subTest(layout=key, order=order):
                    result = self.render(page, order, check=True)
                    self.assertEqual(result["pages"][0]["panels"], spec["count"])
                    self.assertEqual(result["image_count"], 0)
        self.assertFalse(self.out.exists())

    def test_order(self):
        left = template_boxes("two-columns", [600, 500])
        right = template_boxes("two-columns", [600, 500], "rtl")
        self.assertEqual(left, right[::-1])

    def test_missing_page_and_wrong_turn(self):
        with self.assertRaises(ValueError):
            select_pages({"pages": [{"page": 1}, {"page": 3}]}, None)
        with self.assertRaises(ValueError):
            select_pages({"pages": [{"layout": "S1a"}, {"layout": "P2"}]}, None)
        self.assertEqual(len(select_pages({"pages": [{"page": 1}, {"page": 3}]}, "3")), 1)

    def test_refuse_opaque_cutout(self):
        with Image.new("RGB", (48, 48), "white") as source:
            source.save(self.root / "opaque.png")
        with self.assertRaisesRegex(ValueError, "Alpha"):
            self.render({"layout": "D5", "page_size": [320, 454],
                         "panels": [{"source": "p0.png"}, {"source": "p1.png"}],
                         "layers": [{"source": "opaque.png"}]})

    def test_overlay_and_replay(self):
        with Image.new("RGBA", (64, 64)) as layer:
            ImageDraw.Draw(layer).rectangle([2, 2, 10, 10], fill="red")
            layer.save(self.root / "overlay.png")
        result = self.render({"source": "p0.png", "letter_layers": ["overlay.png"]})
        self.assertEqual(result["image_count"], 2)
        row = result["pages"][0]
        with Image.open(row["page_path"]) as final, Image.open(row["unlettered_page_path"]) as clean:
            self.assertEqual(final.size, clean.size)
            self.assertNotEqual(final.getpixel((4, 4)), clean.getpixel((4, 4)))
            self.assertEqual(final.getpixel((44, 44)), clean.getpixel((44, 44)))
        replay = run(result["replay_spec"], check=True, strict=True)
        self.assertEqual(replay["pages"][0]["size"], [64, 64])

    def test_strict_aborts_entire_batch(self):
        spec = self.root / "book.json"
        spec.write_text('{"pages":[{"source":"p0.png"},{"source":"p0.png"}]}', encoding="utf-8")
        with self.assertRaises(ValueError):
            run(spec, strict=True, output_dir=self.out)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_single_variant(self):
        for variant in ("clean", "lettered"):
            result = self.render({"source": "p0.png"}, only=variant)
            self.assertEqual(result["image_count"], 1)
            self.assertTrue(Path(result["pages"][0]["page_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
