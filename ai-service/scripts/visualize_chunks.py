#!/usr/bin/env python3
"""Annotate original PDF pages with chunk boundaries and linked text details.

Usage: python ai-service/scripts/visualize_chunks.py INPUT.pdf
The original is never overwritten; a new PDF is written under snapshots/.
"""
import argparse
from datetime import datetime
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pymupdf
from app.services import chunker, pdf_extractor
from chunk_word_mapping import map_paragraph_words

# Colors are repeated; the chunk number, not color alone, identifies a chunk.
COLORS = ((.75, .05, .05), (.05, .30, .82), (.04, .52, .20),
          (.62, .12, .68), (.75, .34, .02), (.02, .50, .52),
          (.50, .20, .08), (.78, .14, .45), (.38, .42, .02),
          (.18, .20, .52), (.02, .38, .33), (.45, .12, .24))


def reserve_output(source):
    directory = ROOT / 'snapshots'
    directory.mkdir(exist_ok=True)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    for i in range(10000):
        suffix = f'_{i}' if i else ''
        path = directory / f'{source.stem}_chunks_{stamp}{suffix}.pdf'
        if path.resolve() == source.resolve():
            continue
        try:
            with path.open('xb'):
                pass
            return path
        except FileExistsError:
            continue
    raise FileExistsError('Could not reserve an output file')


class TextPages:
    """Readable proportional Latin and CJK text, with explicit per-glyph widths."""
    def __init__(self, doc):
        self.doc = doc
        self.page_no = None
        self.y = 0
        self.latin = pymupdf.Font('helv')
        self.cjk = pymupdf.Font('china-s')

    def new(self):
        page = self.doc.new_page(width=595, height=842)
        self.page_no = page.number
        self.y = 42

    def write(self, text, size=10):
        first = None
        for logical in str(text).split('\n'):
            runs = []
            x = 40.0
            for char in logical:
                cjk = not (32 <= ord(char) < 127)
                font = self.cjk if cjk else self.latin
                width = max(font.text_length(char, fontsize=size), size if cjk else 0)
                if x + width > 550 and runs:
                    pos = self._line(runs, size)
                    first = first or pos
                    runs, x = [], 40.0
                if runs and runs[-1][0] == cjk:
                    runs[-1][1] += char
                else:
                    runs.append([cjk, char])
                x += width
            pos = self._line(runs, size)
            first = first or pos
        return first

    def _line(self, runs, size):
        if self.page_no is None or self.y > 800:
            self.new()
        page = self.doc[self.page_no]
        x = 40.0
        for cjk, text in runs:
            font = self.cjk if cjk else self.latin
            page.insert_text((x, self.y), text, fontsize=size,
                             fontname='china-s' if cjk else 'helv')
            x += sum(max(font.text_length(ch, fontsize=size), size if cjk else 0)
                     for ch in text)
        result = (self.page_no, pymupdf.Rect(40, self.y - size, 550, self.y + 3))
        self.y += size + 5
        return result


def add_link(doc, src, target_page, point):
    number, rect = src
    page = doc[number]
    rotation = page.rotation
    if rotation:
        page.set_rotation(0)
    try:
        page.insert_link({'kind': pymupdf.LINK_GOTO, 'from': rect,
                          'page': target_page, 'to': point})
    finally:
        if rotation:
            page.set_rotation(rotation)


def merge_line_boxes(rects):
    """Combine neighboring word boxes without merging separate columns or lines."""
    merged = []
    for rect in rects:
        rect = pymupdf.Rect(rect)
        if merged:
            previous = merged[-1]
            same_line = abs(previous.y0 - rect.y0) < 2 and abs(previous.y1 - rect.y1) < 2
            gap = rect.x0 - previous.x1
            if same_line and -1 <= gap <= max(8, previous.height * .8):
                merged[-1] = previous | rect
                continue
        merged.append(rect)
    return merged


def comparison_pdf(source, output, blocks, chunks, max_pages, traces=None):
    """Render trace-based word coverage, or coarse block coverage without traces.

    Diagnostic traces follow the baseline span format. Failed mappings are
    labeled and fall back to block rectangles where available; no rectangle is
    invented for an unlocated span. Existing output files are never replaced.
    """
    block_map = {(b['page'], b['order'] + 1): b for b in blocks}
    if traces is not None and len(traces) != len(chunks):
        raise ValueError('Each chunk must have a diagnostic trace')
    output = Path(output)
    if output.resolve() == Path(source).resolve():
        raise ValueError('Output must not overwrite the source PDF')
    # Reserve atomically rather than replacing a previous experiment result.
    with output.open('xb'):
        pass
    try:
        return _render_comparison(source, output, blocks, chunks, max_pages, block_map, traces)
    except BaseException:
        output.unlink(missing_ok=True)
        raise


def _render_comparison(source, output, blocks, chunks, max_pages, block_map, traces):
    coverage = {'source_spans': 0, 'aligned_spans': 0, 'coarse_spans': 0,
                'unlocated_spans': 0, 'separator_spans': 0}
    with pymupdf.open(str(source)) as original, pymupdf.open() as result:
        for pno in range(min(len(original), max_pages)):
            source_page = original[pno]
            page = result.new_page(width=source_page.rect.width + 180, height=source_page.rect.height + 45)
            target = pymupdf.Rect(0, 45, source_page.rect.width, source_page.rect.height + 45)
            rotation = source_page.rotation
            if rotation:
                source_page.set_rotation(0)
            try:
                page.show_pdf_page(target, original, pno, rotate=-rotation)
            finally:
                if rotation:
                    source_page.set_rotation(rotation)
            if traces is None:
                page.insert_text((8, 14), f'PDF page {pno + 1} | COARSE block coverage, not exact boundaries', fontsize=9)
                page.insert_text((8, 28), 'Shared blocks can occur in multiple chunks; numbers identify chunks.', fontsize=8)
            else:
                page.insert_text((8, 14), f'PDF page {pno + 1} | word coverage; partial words shown whole', fontsize=9)
                page.insert_text((8, 28), 'Solid: new; dashed: overlap; dotted: coarse; *: mapping failed.', fontsize=8)
            entries = [(i, c) for i, c in enumerate(chunks) if c['page'] == pno + 1]
            x = source_page.rect.width + 5
            page.insert_text((x, 55), 'COARSE legend' if traces is None else 'Chunk legend', fontsize=9)
            for row, (idx, chunk) in enumerate(entries):
                color = COLORS[idx % len(COLORS)]
                y = 70 + row * 13
                if y > page.rect.height - 8:
                    raise ValueError('Too many chunks for page legend')
                page.draw_rect(pymupdf.Rect(x, y - 7, x + 7, y), color=color, fill=color)
                if traces is not None:
                    failures = 0
                    for span in traces[idx]['spans']:
                        if span['kind'] != 'source':
                            coverage['separator_spans'] += 1
                            continue
                        coverage['source_spans'] += 1
                        block = block_map.get((pno + 1, span['block']))
                        rects = None if block is None else map_paragraph_words(
                            source_page, block, span['paragraph'], span['paragraph_start'], span['paragraph_end'])
                        fallback = rects is None
                        if fallback:
                            failures += 1
                            rects = [] if block is None or any(block.get(k) is None for k in ('x0', 'y0', 'x1', 'y1')) else [
                                pymupdf.Rect(*(block[k] for k in ('x0', 'y0', 'x1', 'y1')))]
                            coverage['coarse_spans' if rects else 'unlocated_spans'] += 1
                        else:
                            coverage['aligned_spans'] += 1
                        dash = ('[1 2 4 2] 0' if span['overlap'] else '[1 3] 0') if fallback else ('[4 3] 0' if span['overlap'] else None)
                        for rect in merge_line_boxes(rects):
                            rect = rect * source_page.rotation_matrix
                            rect += (0, 45, 0, 45)
                            page.draw_rect(rect, color=color, width=1, dashes=dash)
                    suffix = f' *{failures} failed' if failures else ''
                    page.insert_text((x + 11, y), f'C{idx}{suffix}', fontsize=8)
                    continue
                page.insert_text((x + 11, y), f'C{idx}  ({len(chunk["blocks"])} blocks)', fontsize=8, color=(0, 0, 0))
                labeled = False
                for block_id in chunk['blocks']:
                    block = block_map.get((pno + 1, block_id))
                    if not block or any(block.get(k) is None for k in ('x0', 'y0', 'x1', 'y1')):
                        continue
                    rect = pymupdf.Rect(*(block[k] for k in ('x0', 'y0', 'x1', 'y1')))
                    # Extractor coordinates are unrotated. Transform for the displayed page.
                    rect = rect * source_page.rotation_matrix
                    rect += (0, 45, 0, 45)
                    page.draw_rect(rect, color=color, width=1, dashes='[2 2] 0')
                    if not labeled:
                        page.insert_text((rect.x0, max(45 + 6, rect.y0 + 6 + (row % 3) * 6)),
                                         f'C{idx}', fontsize=6, color=color)
                        labeled = True
        result.save(str(output), garbage=4, deflate=True)
    return coverage if traces is not None else None


def generate(source):
    source = Path(source).resolve()
    blocks, count = pdf_extractor.extract_blocks(str(source))
    traces = []
    chunks = chunker.build_chunks(blocks, diagnostic=traces)
    block_map = {(b['page'], b['order'] + 1): b for b in blocks}
    by_page = [[] for _ in range(count)]
    for chunk, trace in zip(chunks, traces):
        by_page[chunk['page'] - 1].append((chunk, trace))
    out = reserve_output(source)
    try:
        with pymupdf.open(str(source)) as doc:
            # Map against untouched source pages before inserting any labels or shapes.
            mapped = {}
            stats = {'precise_spans': 0, 'coarse_spans': 0, 'unlocated_spans': 0}
            for chunk, trace in zip(chunks, traces):
                page = doc[chunk['page'] - 1]
                for span in trace['spans']:
                    if span['kind'] != 'source':
                        continue
                    block = block_map.get((chunk['page'], span['block']))
                    rects = None if block is None else map_paragraph_words(
                        page, block, span['paragraph'],
                        span['paragraph_start'], span['paragraph_end'])
                    status = 'precise'
                    if rects is None:
                        status = 'coarse'
                        if block is None or any(block.get(k) is None for k in ('x0', 'y0', 'x1', 'y1')):
                            status = 'unlocated'
                            rects = []
                            stats['unlocated_spans'] += 1
                        else:
                            rects = [pymupdf.Rect(block['x0'], block['y0'], block['x1'], block['y1'])]
                        stats['coarse_spans'] += 1
                    else:
                        stats['precise_spans'] += 1
                    mapped[id(span)] = (status, rects)
            writer = TextPages(doc)
            targets = {}
            detail_returns = []
            for chunk, trace in zip(chunks, traces):
                writer.new()
                idx = chunk['chunk_index']
                targets[idx] = writer.write(f"Chunk C{idx}    PDF page {chunk['page']}    {chunk['char_count']} characters", 12)
                back = writer.write('Return to original page')
                detail_returns.append((back, chunk['page'] - 1))
                writer.write(f"Overlap: {trace['overlap_length']} characters. Solid = new; dashed = overlap; dotted = coarse block.")
                writer.write('Complete chunk text:')
                writer.write(chunk['content'])
                writer.write('Sources (offsets refer to stripped paragraph text):')
                for span in trace['spans']:
                    if span['kind'] != 'source':
                        continue
                    role = 'overlap' if span['overlap'] else 'new'
                    status, _ = mapped[id(span)]
                    writer.write(f"{role} [{status}]: block {span['block']}, paragraph {span['paragraph']}, "
                                 f"paragraph [{span['paragraph_start']}, {span['paragraph_end']})")
            label_links = []
            for page_no, entries in enumerate(by_page):
                if not entries:
                    continue
                page = doc[page_no]
                # Drawing coordinates, like extraction coordinates, are unrotated.
                # PyMuPDF's drawing transform otherwise depends on page rotation.
                rotation = page.rotation
                if rotation:
                    page.set_rotation(0)
                # Labels are in a compact strip at the page top. Their click areas do not overlap.
                width = page.cropbox.width
                columns = max(1, int(width // 48))
                labels = []
                for n, (chunk, trace) in enumerate(entries):
                    idx = chunk['chunk_index']
                    color = COLORS[idx % len(COLORS)]
                    coarse = False
                    for span in trace['spans']:
                        if span['kind'] != 'source':
                            continue
                        status, rects = mapped[id(span)]
                        fallback = status != 'precise'
                        coarse |= fallback
                        dash = ('[1 2 4 2] 0' if span['overlap'] else '[1 3] 0') if fallback else ('[4 3] 0' if span['overlap'] else None)
                        for rect in merge_line_boxes(rects):
                            if rect.is_empty or rect.is_infinite:
                                continue
                            page.draw_rect(rect, color=color, width=.7, dashes=dash, overlay=True)
                    labels.append((n, idx, color, coarse))
                # Add labels only after mapping every span; they otherwise alter page text extraction.
                for n, idx, color, coarse in labels:
                    x = 3 + (n % columns) * 48
                    y = 3 + (n // columns) * 12
                    rect = pymupdf.Rect(x, y, min(x + 46, width), y + 11)
                    page.draw_rect(rect, color=color, fill=(1, 1, 1), fill_opacity=.85, width=.5)
                    page.insert_text((x + 2, y + 8), f"C{idx}{'*' if coarse else ''}", fontsize=7, color=color)
                    label_links.append(((page_no, rect), targets[idx]))
                if rotation:
                    page.set_rotation(rotation)
            for src, target in label_links:
                add_link(doc, src, target[0], target[1].tl)
            for src, page_no in detail_returns:
                add_link(doc, src, page_no, pymupdf.Point(0, 0))
            doc.save(str(out), garbage=4, deflate=True)
    except BaseException:
        out.unlink(missing_ok=True)
        raise
    return out, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    args = parser.parse_args()
    try:
        output, stats = generate(args.pdf)
        print(output)
        print(stats)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f'Error: {exc}\n')


if __name__ == '__main__':
    main()
