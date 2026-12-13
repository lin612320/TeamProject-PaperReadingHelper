import unittest

import pymupdf

from scripts.chunk_word_mapping import map_paragraph_words


def extracted_block(page):
    raw = next(b for b in page.get_text('blocks', sort=True) if b[6] == 0)
    return {'page': page.number + 1, 'order': 0, 'text': raw[4].strip(),
            'x0': raw[0], 'y0': raw[1], 'x1': raw[2], 'y1': raw[3]}


class FakePage:
    number = 0

    def __init__(self, text, words):
        self.text = text
        self.words = words

    def get_text(self, kind, sort=False):
        if kind == 'blocks':
            return [(0, 0, 100, 100, self.text + '\n', 0, 0)]
        return self.words


def fake_block(text):
    return {'page': 1, 'order': 0, 'text': text, 'x0': 0, 'y0': 0, 'x1': 100, 'y1': 100}


def word(text, index):
    return (index * 10, 0, index * 10 + 8, 10, text, 0, 0, index)


class MappingTests(unittest.TestCase):
    def test_real_pdf_partial_word_and_line_break(self):
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((50, 60), 'alpha beta\ngamma delta')
            block = extracted_block(page)
            self.assertEqual(block['text'], 'alpha beta\ngamma delta')
            words = page.get_text('words')
            rects = map_paragraph_words(page, block, 1, 7, 16)
            self.assertEqual(rects, [pymupdf.Rect(words[1][:4]), pymupdf.Rect(words[2][:4])])
            self.assertIsNone(map_paragraph_words(page, block, 1, 10, 11))

    def test_rotated_crop_returns_unrotated_crop_relative_coordinates(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=400, height=500)
            page.insert_text((90, 100), 'rotation check')
            page.set_cropbox(pymupdf.Rect(40, 50, 350, 450))
            for rotation in (0, 90, 180, 270):
                page.set_rotation(rotation)
                block = extracted_block(page)
                words = page.get_text('words')
                rect = map_paragraph_words(page, block, 1, 0, 8)[0]
                self.assertEqual(rect, pymupdf.Rect(words[0][:4]))
                self.assertAlmostEqual(rect.x0, 50, places=3)
                visible = rect * page.rotation_matrix
                self.assertTrue(page.rect.contains(visible))

    def test_paragraph_number_stripping_and_newlines(self):
        text = 'one\nline\n\n  12  \n\n  third word  \nnext'
        words = [word(t, i) for i, t in enumerate(['one', 'line', '12', 'third', 'word', 'next'])]
        page = FakePage(text, words)
        block = fake_block(text)
        self.assertEqual(map_paragraph_words(page, block, 2, 0, 2), [pymupdf.Rect(words[2][:4])])
        self.assertEqual(map_paragraph_words(page, block, 3, 6, 15),
                         [pymupdf.Rect(words[4][:4]), pymupdf.Rect(words[5][:4])])
        self.assertIsNone(map_paragraph_words(page, block, 3, 5, 6))

    def test_fail_closed_for_text_order_or_identity_mismatch(self):
        text = 'alpha beta'
        block = fake_block(text)
        for words in ([word('beta', 0), word('alpha', 1)],
                      [word('alpha', 0), word('bet', 1)],
                      [word('alpha', 0), word('beta', 1), word('x', 2)]):
            self.assertIsNone(map_paragraph_words(FakePage(text, words), block, 1, 0, 5))
        page = FakePage(text, [word('alpha', 0), word('beta', 1)])
        for changes in ({'text': 'alpha  beta'}, {'order': 1}, {'page': 2}, {'x0': 1}):
            self.assertIsNone(map_paragraph_words(page, {**block, **changes}, 1, 0, 5))
        self.assertIsNone(map_paragraph_words(FakePage('alpha\x00 beta', page.words), block, 1, 0, 5))
        self.assertIsNone(map_paragraph_words(FakePage(text, [word('alphabeta', 0)]), block, 1, 0, 5))

    def test_invalid_ranges_and_coordinates(self):
        text = 'one two'
        block = fake_block(text)
        page = FakePage(text, [word('one', 0), word('two', 1)])
        for args in ((0, 0, 1), (2, 0, 1), (1, -1, 1), (1, 1, 1), (1, 0, 8), (True, 0, 1)):
            self.assertIsNone(map_paragraph_words(page, block, *args))
        bad = FakePage(text, [word('one', 0), (0, 0, 0, 1, 'two', 0, 0, 1)])
        self.assertIsNone(map_paragraph_words(bad, block, 1, 0, 3))


if __name__ == '__main__':
    unittest.main()
