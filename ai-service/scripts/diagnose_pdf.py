#!/usr/bin/env python3
"""Create a linked block, paragraph and chunk diagnostic PDF.

Run from any directory with the ai-service virtual environment's Python:
    python /path/to/ai-service/scripts/diagnose_pdf.py input.pdf
Use --help for options. Output is always created under ai-service/snapshots.
Block numbers are one-based extractor order per page; reading order is zero-based.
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

FONT = "china-s"
SIZE = 10
LINE = 14
MARGIN = 40


def _output_path(source):
    directory = ROOT / "snapshots"
    directory.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    for suffix in range(10000):
        extra = f"_{suffix}" if suffix else ""
        path = directory / f"{source.stem}_block_paragraph_{stamp}{extra}.pdf"
        if path.resolve() == source.resolve():
            continue
        try:
            with path.open("xb"):
                pass
            return path
        except FileExistsError:
            continue
    raise FileExistsError("Could not reserve a unique snapshot filename")


class Pages:
    """Simple character-wrapping paginator; returns positions for links."""
    def __init__(self, doc):
        self.doc = doc
        self.font = pymupdf.Font(fontname=FONT)
        self.number = None
        self.y = 0

    def new_page(self):
        page = self.doc.new_page(width=595, height=842)
        self.number = page.number
        self.y = MARGIN

    def write(self, text):
        first = None
        for logical in str(text).split("\n"):
            line = ""
            width = 0
            for char in logical:
                cw = self.font.char_lengths(char, fontsize=SIZE)[0]
                # Built-in CJK fonts can render wider than Font.char_lengths()
                # reports for mixed Latin/CJK text. Keep a generous right margin
                # so the PDF renderer does not clip the final glyphs.
                if line and width + cw > (595 - 2 * MARGIN) * 0.8:
                    pos = self._line(line)
                    first = first or pos
                    line, width = "", 0
                line += char
                width += cw
            pos = self._line(line)
            first = first or pos
        return first

    def _line(self, text):
        if self.number is None or self.y + LINE > 842 - MARGIN:
            self.new_page()
        page = self.doc[self.number]
        page.insert_text((MARGIN, self.y + SIZE), text, fontname=FONT, fontsize=SIZE)
        rect = pymupdf.Rect(MARGIN, self.y, 595 - MARGIN, self.y + LINE)
        pos = (self.number, rect)
        self.y += LINE
        return pos


def _link(doc, source, dest_page, dest_point):
    page_no, rect = source
    doc[page_no].insert_link({"kind": pymupdf.LINK_GOTO, "from": rect,
                              "page": dest_page, "to": dest_point})


def generate(source):
    source = Path(source).resolve()
    splitter = getattr(chunker, "_split_block_paragraphs", None)
    if splitter is None:
        raise RuntimeError("app.services.chunker._split_block_paragraphs is required")
    blocks, page_count = pdf_extractor.extract_blocks(str(source))
    traces = []
    chunks = chunker.build_chunks(blocks, diagnostic=traces)
    groups = [[] for _ in range(page_count)]
    for block in blocks:
        groups[block["page"] - 1].append(block)
    for group in groups:
        layout = chunker.build_page_layout(group)
        for block, order in chunker._order_page_blocks(group, layout):
            block["diagnostic_reading_order"] = order

    output = _output_path(source)
    try:
        with pymupdf.open(str(source)) as doc:
            writer = Pages(doc)
            writer.write("Block directory (number = extractor order, starting at 1)")
            directory_links = []
            for block in blocks:
                label = (f"Page {block['page']} / Block {block['order'] + 1}  "
                         f"reading_order={block['diagnostic_reading_order']}")
                directory_links.append((writer.write(label), block))
            targets = {}
            returns = []
            for block in blocks:
                writer.new_page()
                target = writer.write(f"Page {block['page']} / Block {block['order'] + 1}  "
                                      f"reading_order={block['diagnostic_reading_order']}")
                targets[id(block)] = target
                back = writer.write("Return to original block")
                returns.append((back, block))
                bbox = tuple(block.get(key) for key in
                             ("bbox_x0", "bbox_y0", "bbox_x1", "bbox_y1"))
                writer.write(f"Normalized block bbox: {bbox}")
                writer.write("Block text:")
                writer.write(block["text"])
                for index, (raw, stripped, status) in enumerate(splitter(block["text"]), 1):
                    writer.write(f"Paragraph {index} status={status}")
                    # repr preserves whitespace and control characters unambiguously.
                    writer.write("raw: " + repr(raw))
                    writer.write("stripped: " + repr(stripped))
            writer.new_page()
            writer.write("Chunk directory (index is zero-based)")
            chunk_directory = []
            for chunk in chunks:
                chunk_directory.append((writer.write(
                    f"Chunk {chunk['chunk_index']} / Page {chunk['page']} / "
                    f"{chunk['char_count']} chars"), chunk['chunk_index']))
            chunk_targets = {}
            chunk_links = []
            block_lookup = {(b['page'], b['order'] + 1): b for b in blocks}
            for chunk, trace in zip(chunks, traces):
                writer.new_page()
                chunk_targets[chunk['chunk_index']] = writer.write(
                    f"Chunk {chunk['chunk_index']} / Page {chunk['page']} / "
                    f"{chunk['char_count']} chars")
                bbox = tuple(chunk.get(k) for k in ('bbox_x0', 'bbox_y0', 'bbox_x1', 'bbox_y1'))
                writer.write(f"Official chunk bbox: {bbox}; mode={chunk['bbox_mode']}")
                writer.write("Mode is not sentence-level precision; source boxes are block-level.")
                writer.write(f"Overlap: {trace['overlap_length']} chars; offsets are zero-based, end-exclusive.")
                writer.write("Paragraph offsets refer to stripped paragraph text. Separators are inserted.")
                writer.write("Complete chunk text (repr preserves whitespace):")
                writer.write(repr(chunk['content']))
                writer.write("Source spans in chunk order:")
                seen = set()
                for span in trace['spans']:
                    interval = f"[{span['start']}, {span['end']})"
                    role = "overlap" if span['overlap'] else "new"
                    if span['kind'] == 'separator':
                        writer.write(f"{interval} {role}: inserted separator")
                        continue
                    label = (f"{interval} {role}: Block {span['block']} / "
                             f"Paragraph {span['paragraph']} "
                             f"paragraph[{span['paragraph_start']}, {span['paragraph_end']})")
                    link = writer.write(label)
                    block = block_lookup.get((chunk['page'], span['block']))
                    if block is not None:
                        chunk_links.append((link, targets[id(block)]))
                    seen.add((span['block'], span['overlap'], span['bbox']))
                preview_link = writer.write("Open location preview")
                original_link = writer.write("Go to original page")
                chunk_links.append((original_link, (chunk['page'] - 1, pymupdf.Rect(0, 0, 1, 1))))
                # Separate page image avoids overlaying unrelated chunks on the source PDF.
                original = doc[chunk['page'] - 1]
                pix = original.get_pixmap(dpi=90, alpha=False)
                preview = doc.new_page(width=595, height=842)
                chunk_links.append((preview_link, (preview.number, pymupdf.Rect(0, 0, 1, 1))))
                preview.insert_text((30, 24), f"Chunk {chunk['chunk_index']} location preview", fontsize=10)
                preview.insert_text((30, 40), "Red: official chunk box; blue: source; orange: overlap source", fontsize=8)
                scale = min(535 / pix.width, 770 / pix.height)
                image = pymupdf.Rect(30, 52, 30 + pix.width * scale, 52 + pix.height * scale)
                preview.insert_image(image, pixmap=pix)

                def box(rect, color):
                    if rect is None or any(v is None for v in rect):
                        return
                    x0, y0, x1, y1 = rect
                    preview.draw_rect(pymupdf.Rect(image.x0 + x0 * image.width,
                                                  image.y0 + y0 * image.height,
                                                  image.x0 + x1 * image.width,
                                                  image.y0 + y1 * image.height),
                                      color=color, width=1.2)

                for _number, overlap, source_bbox in sorted(seen, key=lambda x: (x[0], x[1])):
                    box(source_bbox, (1, .55, 0) if overlap else (0, .35, 1))
                box(bbox, (1, 0, 0))
                chunk_links.append(((preview.number, pymupdf.Rect(30, 5, 500, 28)),
                                    chunk_targets[chunk['chunk_index']]))
            for src, index in chunk_directory:
                chunk_links.append((src, chunk_targets[index]))
            for src, target in chunk_links:
                _link(doc, src, target[0], target[1].tl)
            # Original page drawing and link rectangles use PyMuPDF's unrotated,
            # crop-relative coordinates, as returned by the extractor.
            for block in blocks:
                page = doc[block["page"] - 1]
                bbox = tuple(block.get(k) for k in ("bbox_x0", "bbox_y0", "bbox_x1", "bbox_y1"))
                if any(v is None for v in bbox):
                    continue
                rect = pymupdf.Rect(block["x0"], block["y0"], block["x1"], block["y1"])
                if rect.is_empty or rect.is_infinite:
                    continue
                page.draw_rect(rect, color=(0.9, 0.1, 0.1), width=1, overlay=True)
                # Place the label above the block where possible; do not paint
                # a white background over the PDF's text. Both the block and
                # its number link to the detail page.
                width, height = page.cropbox.width, page.cropbox.height
                label_width = max(16, len(str(block["order"] + 1)) * 5 + 2)
                x = min(max(0, rect.x0), max(0, width - label_width))
                y = max(0, min(rect.y0 - 10, height - 10))
                label_rect = pymupdf.Rect(x, y, x + label_width, y + 10)
                page.insert_text((x, y + 8), str(block["order"] + 1),
                                 fontsize=8, color=(0.8, 0, 0), overlay=True)
                # insert_link on rotated, cropped pages otherwise applies the crop
                # offset twice. Write the annotation in unrotated page coordinates.
                rotation = page.rotation
                if rotation:
                    page.set_rotation(0)
                try:
                    _link(doc, (block["page"] - 1, rect | label_rect), targets[id(block)][0],
                          targets[id(block)][1].tl)
                finally:
                    if rotation:
                        page.set_rotation(rotation)
            for src, block in directory_links:
                target = targets[id(block)]
                _link(doc, src, target[0], target[1].tl)
            for src, block in returns:
                # A page-top fallback makes bbox-less blocks reachable both ways.
                point = pymupdf.Point(block["x0"], block["y0"]) if block.get("bbox_x0") is not None else pymupdf.Point(0, 0)
                destination = doc[block["page"] - 1]
                rotation = destination.rotation
                if rotation:
                    destination.set_rotation(0)
                try:
                    _link(doc, src, block["page"] - 1, point)
                finally:
                    if rotation:
                        destination.set_rotation(rotation)
            doc.save(str(output), garbage=4, deflate=True)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf", type=Path, help="input PDF (never overwritten)")
    args = parser.parse_args()
    try:
        print(generate(args.pdf))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"Error: {exc}\n")


if __name__ == "__main__":
    main()
