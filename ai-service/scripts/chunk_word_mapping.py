"""Conservative word rectangles for extractor blocks and diagnostic paragraphs.

Coordinates are PyMuPDF points in the unrotated, crop-relative page coordinate
system (the same as ``page.get_text('words')``), not normalized or display
coordinates. For display coordinates multiply each rectangle by
``page.rotation_matrix``; normalize using the rotated ``page.rect`` if needed.
"""

import math
import re

import pymupdf

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def map_paragraph_words(page, block, paragraph_number, start, end):
    """Return whole-word Rects intersecting [start, end), or None if unprovable.

    ``block`` is an unmodified pdf_extractor.extract_blocks() result for this
    page. Paragraph numbers are one-based, including empty/filtered entries of
    ``block['text'].split('\\n\\n')``. Offsets are zero-based, end-exclusive
    Python character offsets in that entry after strip(). A partial word returns
    its entire rectangle. Whitespace-only and empty ranges cannot be located.

    The complete extractor block is revalidated against the current page, then
    all its non-whitespace characters must match the page words in exact order.
    No fuzzy matching, hyphen repair, or search for a similar occurrence occurs.
    """
    try:
        if (type(paragraph_number) is not int or type(start) is not int or
                type(end) is not int or paragraph_number < 1 or
                block['page'] != page.number + 1 or type(block['order']) is not int or
                block['order'] < 0 or not isinstance(block['text'], str)):
            return None
        paragraphs = block['text'].split('\n\n')
        if paragraph_number > len(paragraphs):
            return None
        raw_para = paragraphs[paragraph_number - 1]
        paragraph = raw_para.strip()
        if not (0 <= start < end <= len(paragraph)):
            return None

        # Replicate extraction and its order, including the removal of empty blocks.
        candidates = []
        for item in page.get_text('blocks', sort=True):
            if item[6] != 0:
                continue
            cleaned = _CONTROL.sub('', item[4]).strip()
            if cleaned:
                candidates.append((item, cleaned))
        if block['order'] >= len(candidates):
            return None
        item, text = candidates[block['order']]
        if text != block['text'] or any(block[k] != item[i] for i, k in enumerate(('x0', 'y0', 'x1', 'y1'))):
            return None
        # Control removal destroys a direct character correspondence; fail closed.
        if _CONTROL.search(item[4]):
            return None
        words = [w for w in page.get_text('words', sort=False) if w[5] == item[5]]
        if not words:
            return None
        positions = [i for i, char in enumerate(text) if not char.isspace()]
        word_chars = ''.join(w[4] for w in words)
        if (any(not w[4] or any(c.isspace() for c in w[4]) for w in words) or
                ''.join(text[i] for i in positions) != word_chars):
            return None
        para_offset = sum(len(p) + 2 for p in paragraphs[:paragraph_number - 1])
        para_offset += len(raw_para) - len(raw_para.lstrip())
        left, right = para_offset + start, para_offset + end
        result = []
        cursor = 0
        for word in words:
            rect = pymupdf.Rect(word[:4])
            if rect.is_empty or rect.is_infinite or not all(math.isfinite(v) for v in rect):
                return None
            indices = positions[cursor:cursor + len(word[4])]
            # A single extracted word cannot legitimately span source whitespace.
            if indices[-1] - indices[0] + 1 != len(indices):
                return None
            if any(left <= index < right for index in indices):
                result.append(rect)
            cursor += len(word[4])
        return result or None
    except (KeyError, IndexError, TypeError, ValueError, AttributeError, OverflowError):
        return None
