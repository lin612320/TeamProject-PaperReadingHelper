"""#83 第一阶段：双栏中明确单栏的引用框及保守回退。"""

import unittest

from app.services.chunker import (
    _pieces_in_one_column,
    _single_column_orders,
    build_chunks,
    build_page_layout,
    _order_page_blocks,
)


def block(text, x0, y0, x1, y1):
    return {
        "page": 1, "text": text,
        "bbox_x0": x0, "bbox_y0": y0,
        "bbox_x1": x1, "bbox_y1": y1,
    }


class ColumnBboxTests(unittest.TestCase):
    def setUp(self):
        self.blocks = [
            block(char * 300, x0, y, x1, y + 0.16)
            for x0, x1, chars in ((0.08, 0.44, "abc"), (0.56, 0.92, "def"))
            for char, y in zip(chars, (0.10, 0.35, 0.60))
        ]

    def test_double_column_chunks_and_overlap(self):
        self.assertEqual(build_page_layout(self.blocks)["layout"], "double")
        chunks = build_chunks(self.blocks)
        self.assertEqual(len(chunks), 3)
        self.assertEqual([chunk["bbox_mode"] for chunk in chunks],
                         ["precise", "block", "precise"])
        self.assertLessEqual(chunks[0]["bbox_x1"], 0.44)
        self.assertEqual(chunks[2]["bbox_x0"], 0.56)
        self.assertLess(chunks[1]["bbox_x0"], 0.5)
        self.assertGreater(chunks[1]["bbox_x1"], 0.5)
        self.assertEqual(chunks[0]["content"], "a" * 300 + "\n\n" + "b" * 300)
        self.assertTrue(chunks[1]["content"].startswith("b" * 100 + "\n\n"))
        self.assertEqual([c["chunk_index"] for c in chunks], [0, 1, 2])

    def test_crossing_unknown_and_distinct_bands_are_not_precise(self):
        bbox = (0.1, 0.1, 0.4, 0.2)
        pieces = [("text", bbox, 0), ("text", bbox, 1)]
        self.assertFalse(_pieces_in_one_column(pieces, {0: (0, 0), 1: (0, 1)}))
        self.assertFalse(_pieces_in_one_column(pieces, {0: (0, 0), 1: (1, 0)}))
        self.assertFalse(_pieces_in_one_column(pieces, {0: (0, 0)}))
        self.assertFalse(_pieces_in_one_column([("text", None, 0)], {0: (0, 0)}))

    def test_spanning_and_invalid_blocks_have_no_column(self):
        spanning = block("heading", 0.1, 0.1, 0.9, 0.2)
        invalid = block("missing", None, 0.3, None, 0.4)
        band = {"layout": "double", "gutter": 0.5,
                "blocks": [self.blocks[0], spanning, invalid]}
        layout = {"layout": "double", "bands": [band]}
        ordered = [(self.blocks[0], 0), (spanning, 1), (invalid, 2)]
        self.assertEqual(_single_column_orders(layout, ordered), {0: (0, 0)})

    def test_single_column_behavior_unchanged(self):
        blocks = [block("single column text", 0.1, 0.1, 0.9, 0.2)]
        layout = build_page_layout(blocks)
        self.assertEqual(_single_column_orders(layout, _order_page_blocks(blocks, layout)), {})
        chunk = build_chunks(blocks)[0]
        self.assertEqual(chunk["content"], "single column text")
        self.assertEqual(chunk["bbox_mode"], "precise")
        self.assertEqual((chunk["bbox_x0"], chunk["bbox_x1"]), (0.1, 0.9))


if __name__ == "__main__":
    unittest.main()
