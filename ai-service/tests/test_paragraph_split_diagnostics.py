"""Ensure diagnostic paragraph splitting matches the original chunk rules."""

import unittest

from app.services.chunker import _split_block_paragraphs, build_chunks


class ParagraphSplitDiagnosticsTests(unittest.TestCase):
    def test_split_and_filter_match_original_rules(self):
        samples = [
            "", "  ", "a\n\nb", "\n\n1234\n\n12345\n\n  text  \n\n",
            "1\n\n \n\n  １２３  \n\ntext\nline\n\nmore",
        ]
        for text in samples:
            with self.subTest(text=text):
                expected = []
                for para in text.split("\n\n"):
                    para = para.strip()
                    if para and not (len(para) <= 4 and para.isdigit()):
                        expected.append(para)
                actual = [para for _, para, status in _split_block_paragraphs(text)
                          if status == "keep"]
                self.assertEqual(actual, expected)

    def test_report_preserves_raw_and_filter_status(self):
        self.assertEqual(list(_split_block_paragraphs(" a \n\n 12 \n\n \n\nb")), [
            (" a ", "a", "keep"), (" 12 ", "12", "short_numeric"),
            (" ", "", "empty"), ("b", "b", "keep"),
        ])

    def test_chunk_content_still_uses_filtered_paragraphs(self):
        blocks = [{"page": 1, "text": " A \n\n12\n\n B ",
                   "bbox_x0": 0.1, "bbox_y0": 0.1,
                   "bbox_x1": 0.9, "bbox_y1": 0.2}]
        chunks = build_chunks(blocks)
        self.assertEqual([chunk["content"] for chunk in chunks], ["A\n\nB"])


if __name__ == "__main__":
    unittest.main()
