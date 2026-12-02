"""#83 双栏主栏框、60% 阈值与切片回归。"""

import unittest
from unittest.mock import patch

from app.services.chunker import _dominant_column_bbox, build_chunks, build_page_layout


def block(text, x0, y0, x1, y1):
    return {"page": 1, "text": text, "bbox_x0": x0, "bbox_y0": y0,
            "bbox_x1": x1, "bbox_y1": y1}


def box(chunk):
    return tuple(chunk["bbox_" + key] for key in ("x0", "y0", "x1", "y1"))


def chunks_with_layout(blocks):
    layout = {"layout": "double", "bands": [{"layout": "double", "gutter": 0.5,
                                               "blocks": blocks}]}
    with patch("app.services.chunker.build_page_layout", return_value=layout):
        return build_chunks(blocks)


class ColumnBboxTests(unittest.TestCase):
    def test_sixty_percent_left(self):
        blocks = [block(str(i) * 50, 0.1 if i < 3 else 0.6,
                        0.1 + i * 0.1, 0.4 if i < 3 else 0.9,
                        0.15 + i * 0.1) for i in range(5)]
        chunk = chunks_with_layout(blocks)[0]
        self.assertEqual(chunk["bbox_mode"], "precise")
        self.assertEqual(box(chunk), (0.1, 0.1, 0.4, 0.35))
        self.assertEqual(chunk["content"], "\n\n".join(b["text"] for b in blocks))

    def test_sixty_percent_right(self):
        blocks = [block(str(i) * 50, 0.1 if i < 2 else 0.6,
                        0.1 + i * 0.1, 0.4 if i < 2 else 0.9,
                        0.15 + i * 0.1) for i in range(5)]
        chunk = chunks_with_layout(blocks)[0]
        self.assertEqual(chunk["bbox_mode"], "precise")
        self.assertEqual(box(chunk), (0.6, 0.3, 0.9, 0.55))

    def test_unique_majority_below_sixty_is_block(self):
        blocks = [block(str(i) * 30, 0.1 if i < 4 else 0.6,
                        0.1 + i * 0.08, 0.4 if i < 4 else 0.9,
                        0.15 + i * 0.08) for i in range(7)]
        chunk = chunks_with_layout(blocks)[0]
        self.assertEqual(chunk["bbox_mode"], "block")
        self.assertEqual(box(chunk), (0.1, 0.1, 0.4, 0.39))

    def test_tie_keeps_full_union_and_block(self):
        blocks = [block("a" * 50, 0.1, 0.1, 0.4, 0.2),
                  block("b" * 50, 0.6, 0.2, 0.9, 0.3)]
        chunk = chunks_with_layout(blocks)[0]
        self.assertEqual(chunk["bbox_mode"], "block")
        self.assertEqual(box(chunk), (0.1, 0.1, 0.9, 0.3))

    def test_spanning_and_missing_block_do_not_mark_precise(self):
        for special in (block("cross", 0.1, 0.3, 0.9, 0.4),
                        block("missing", None, None, None, None)):
            blocks = [block("a" * 50, 0.1, 0.1, 0.4, 0.2), special]
            with self.subTest(special=special):
                self.assertEqual(chunks_with_layout(blocks)[0]["bbox_mode"], "block")

    def test_source_blocks_are_counted_once(self):
        left = (0.1, 0.1, 0.4, 0.2)
        right = (0.6, 0.3, 0.9, 0.4)
        pieces = [("a", left, 0), ("b", left, 0), ("c", right, 1)]
        self.assertIsNone(_dominant_column_bbox(pieces, {0: (0, 0), 1: (0, 1)}))
        pieces.append(("d", right, 2))
        self.assertEqual(_dominant_column_bbox(pieces, {
            0: (0, 0), 1: (0, 1), 2: (0, 1),
        }), (right, 2, 3))

    def test_unknown_and_cross_band_fall_back(self):
        left = (0.1, 0.1, 0.4, 0.2)
        pieces = [("a", left, 0), ("b", left, 1)]
        self.assertIsNone(_dominant_column_bbox([], {}))
        self.assertIsNone(_dominant_column_bbox(pieces, {0: (0, 0)}))
        self.assertIsNone(_dominant_column_bbox(pieces, {0: (0, 0), 1: (1, 0)}))
        self.assertIsNone(_dominant_column_bbox([("a", None, 0)], {0: (0, 0)}))

    def test_double_column_preserves_chunks_and_overlap(self):
        blocks = [block(char * 300, x0, y, x1, y + 0.16)
                  for x0, x1, chars in ((0.08, 0.44, "abc"), (0.56, 0.92, "def"))
                  for char, y in zip(chars, (0.10, 0.35, 0.60))]
        self.assertEqual(build_page_layout(blocks)["layout"], "double")
        chunks = build_chunks(blocks)
        self.assertEqual(len(chunks), 3)
        self.assertEqual([c["bbox_mode"] for c in chunks], ["precise"] * 3)
        self.assertEqual((chunks[1]["bbox_x0"], chunks[1]["bbox_x1"]), (0.08, 0.44))
        self.assertEqual(chunks[0]["content"], "a" * 300 + "\n\n" + "b" * 300)
        self.assertTrue(chunks[1]["content"].startswith("b" * 100 + "\n\n"))
        self.assertEqual([c["chunk_index"] for c in chunks], [0, 1, 2])

    def test_single_column_and_missing_bbox(self):
        chunk = build_chunks([block("single", 0.1, 0.1, 0.9, 0.2)])[0]
        self.assertEqual(chunk["content"], "single")
        self.assertEqual(chunk["bbox_mode"], "precise")
        self.assertEqual(box(chunk), (0.1, 0.1, 0.9, 0.2))
        missing = build_chunks([block("missing", None, None, None, None)])[0]
        self.assertIsNone(missing["bbox_mode"])
        self.assertEqual(box(missing), (None, None, None, None))


if __name__ == "__main__":
    unittest.main()
