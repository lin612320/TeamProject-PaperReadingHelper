import importlib.util
from pathlib import Path

import pymupdf
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "diagnose_pdf.py"
spec = importlib.util.spec_from_file_location("diagnose_pdf", SCRIPT)
diagnostic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diagnostic)


def make_pdf(path, rotation=0):
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=500)
    page.insert_text((80, 120), "Hello diagnostic block", fontsize=12)
    page.set_cropbox(pymupdf.Rect(30, 40, 370, 460))
    page.set_rotation(rotation)
    doc.save(path)
    doc.close()


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_links_cropped_rotated_and_unique(tmp_path, monkeypatch, rotation):
    monkeypatch.setattr(diagnostic, "ROOT", tmp_path)
    source = tmp_path / "source.pdf"
    make_pdf(source, rotation)
    before = source.read_bytes()
    first = diagnostic.generate(source)
    second = diagnostic.generate(source)
    assert first != second and first.parent == tmp_path / "snapshots"
    assert source.read_bytes() == before
    with pymupdf.open(first) as doc:
        source_page = doc[0]
        links = source_page.get_links()
        assert len(links) == 1 and links[0]["page"] >= 1
        words = source_page.get_text("words")
        label = next(word for word in words if word[4] == "1")
        assert links[0]["from"].intersects(pymupdf.Rect(label[:4]) * source_page.rotation_matrix)
        detail = doc[links[0]["page"]]
        assert "Hello diagnostic block" in detail.get_text()
        back = next(link for link in detail.get_links() if link["page"] == 0)
        block = diagnostic.pdf_extractor.extract_blocks(str(source))[0][0]
        expected = pymupdf.Point(block["x0"], block["y0"]) * source_page.rotation_matrix
        assert abs(back["to"].x - expected.x) < 2
        assert abs(back["to"].y - expected.y) < 2
        directory = doc[1]
        assert any(link["page"] == links[0]["page"] for link in directory.get_links())
        chunk_directory = next(p for p in doc if "Chunk directory" in p.get_text())
        chunk_link = chunk_directory.get_links()[0]
        detail = doc[chunk_link['page']]
        assert "Complete chunk text" in detail.get_text()
        assert "Block 1 / Paragraph 1" in detail.get_text()
        assert any(link['page'] == links[0]['page'] for link in detail.get_links())
        preview_link = next(link for link in detail.get_links()
                            if "location preview" in doc[link['page']].get_text())
        assert any(link['page'] == chunk_link['page']
                   for link in doc[preview_link['page']].get_links())


def test_unicode_status_pagination_and_missing_bbox(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostic, "ROOT", tmp_path)
    source = tmp_path / "source.pdf"
    make_pdf(source)
    text = "中文测试" * 1000 + "ENDMARK"
    block = {"page": 1, "order": 0, "text": text, "x0": 0, "y0": 0, "x1": 0, "y1": 0,
             "bbox_x0": None, "bbox_y0": None, "bbox_x1": None, "bbox_y1": None}
    monkeypatch.setattr(diagnostic.pdf_extractor, "extract_blocks", lambda path: ([block], 1))
    monkeypatch.setattr(diagnostic.chunker, "_split_block_paragraphs", lambda value: [
        (value, value, "keep"), (" 12 ", "12", "short_numeric"), (" ", "", "empty")])
    output = diagnostic.generate(source)
    with pymupdf.open(output) as doc:
        assert len(doc) > 4
        contents = "\n".join(page.get_text() for page in doc)
        assert "中文测试" in contents and "ENDMARK" in contents
        # The block text and both representations of the kept paragraph must
        # survive page breaks without losing any characters.
        assert contents.replace("\n", "").count(text) == 3
        assert "status=keep" in contents and "status=short_numeric" in contents and "status=empty" in contents
        assert "raw: ' 12 '" in contents
        assert not doc[0].get_links()
        target = doc[1].get_links()[0]["page"]
        assert any(link["page"] == 0 for link in doc[target].get_links())


def test_real_splitter_statuses():
    results = list(diagnostic.chunker._split_block_paragraphs("long enough paragraph\n\n12\n\n"))
    assert any(status == "keep" for _, _, status in results)
    assert any(status == "short_numeric" for _, _, status in results)
