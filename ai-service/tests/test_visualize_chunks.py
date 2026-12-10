import importlib.util
import sys
from pathlib import Path

import pymupdf
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location('visualize_chunks', SCRIPTS / 'visualize_chunks.py')
visual = importlib.util.module_from_spec(spec)
spec.loader.exec_module(visual)


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
def test_original_pages_have_chunk_labels_and_details(tmp_path, monkeypatch, rotation):
    monkeypatch.setattr(visual, 'ROOT', tmp_path)
    source = tmp_path / 'sample.pdf'
    pdf = pymupdf.open()
    page = pdf.new_page(width=400, height=500)
    page.insert_text((80, 120), 'An example paragraph for chunk inspection.', fontsize=12)
    page.set_cropbox(pymupdf.Rect(30, 40, 370, 460))
    page.set_rotation(rotation)
    pdf.save(source)
    pdf.close()
    original = source.read_bytes()
    output, stats = visual.generate(source)
    assert source.read_bytes() == original
    assert stats['precise_spans'] + stats['coarse_spans'] > 0
    with pymupdf.open(output) as result:
        assert result.page_count == 2
        first = result[0]
        assert 'C0' in first.get_text()
        link = next(x for x in first.get_links() if x['page'] == 1)
        detail = result[link['page']]
        assert 'An example paragraph for chunk inspection.' in detail.get_text()
        assert any(x['page'] == 0 for x in detail.get_links())
        word = next(w for w in first.get_text('words') if w[4] == 'example')
        box = pymupdf.Rect(word[:4])
        assert any(pymupdf.Rect(d['rect']).intersects(box) for d in first.get_drawings())


def test_unmappable_text_is_marked_coarse(tmp_path, monkeypatch):
    monkeypatch.setattr(visual, 'ROOT', tmp_path)
    monkeypatch.setattr(visual, 'map_paragraph_words', lambda *args: None)
    source = tmp_path / 'coarse.pdf'
    doc = pymupdf.open()
    doc.new_page().insert_text((80, 120), 'A paragraph for testing.')
    doc.save(source)
    doc.close()
    output, stats = visual.generate(source)
    assert stats['coarse_spans'] > 0
    with pymupdf.open(output) as result:
        assert 'C0*' in result[0].get_text()
        assert '[coarse]' in result[1].get_text()


def test_comparison_never_overwrites_existing_files(tmp_path):
    source = tmp_path / 'source.pdf'
    output = tmp_path / 'existing.pdf'
    with pymupdf.open() as doc:
        doc.new_page().insert_text((80, 120), 'Source')
        doc.save(source)
    original = source.read_bytes()
    output.write_bytes(b'previous result')
    for target in (source, output):
        with pytest.raises((ValueError, FileExistsError)):
            visual.comparison_pdf(source, target, [], [], 1)
    assert source.read_bytes() == original
    assert output.read_bytes() == b'previous result'


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
def test_comparison_rotated_word_alignment(tmp_path, rotation):
    source, output = tmp_path / 'source.pdf', tmp_path / 'result.pdf'
    with pymupdf.open() as doc:
        page = doc.new_page(width=400, height=500)
        page.insert_text((80, 120), 'alpha beta')
        page.set_cropbox(pymupdf.Rect(30, 40, 370, 460))
        page.set_rotation(rotation)
        doc.save(source)
    blocks, _ = visual.pdf_extractor.extract_blocks(str(source))
    span = {'kind': 'source', 'block': 1, 'paragraph': 1,
            'paragraph_start': 0, 'paragraph_end': 5, 'overlap': False}
    visual.comparison_pdf(source, output, blocks, [{'page': 1, 'blocks': [1]}], 1,
                          [{'spans': [span]}])
    with pymupdf.open(output) as doc:
        page = doc[0]
        word = next(w for w in page.get_text('words') if w[4] == 'alpha')
        assert any(pymupdf.Rect(d['rect']).intersects(pymupdf.Rect(word[:4]))
                   for d in page.get_drawings())


def test_comparison_word_traces_show_overlap_and_failures(tmp_path, monkeypatch):
    source = tmp_path / 'source.pdf'
    output = tmp_path / 'comparison.pdf'
    with pymupdf.open() as doc:
        doc.new_page().insert_text((80, 120), 'alpha beta')
        doc.save(source)
    blocks, _ = visual.pdf_extractor.extract_blocks(str(source))
    chunks = [{'page': 1, 'blocks': [1]}, {'page': 1, 'blocks': [1]}]
    def span(start, end, overlap=False):
        return {'kind': 'source', 'block': 1, 'paragraph': 1,
                'paragraph_start': start, 'paragraph_end': end, 'overlap': overlap}
    traces = [{'spans': [span(0, 5)]}, {'spans': [span(0, 5, True), span(6, 10)]}]
    coverage = visual.comparison_pdf(source, output, blocks, chunks, 1, traces)
    assert coverage == {'source_spans': 3, 'aligned_spans': 3, 'coarse_spans': 0,
                        'unlocated_spans': 0, 'separator_spans': 0}
    with pymupdf.open(output) as doc:
        drawings = doc[0].get_drawings()
        assert any('4 3' in d['dashes'] for d in drawings)
        assert 'word coverage' in doc[0].get_text()
    monkeypatch.setattr(visual, 'map_paragraph_words', lambda *args: None)
    failed = tmp_path / 'failed.pdf'
    coverage = visual.comparison_pdf(source, failed, blocks, chunks, 1, traces)
    assert coverage['coarse_spans'] == 3 and coverage['aligned_spans'] == 0
    with pymupdf.open(failed) as doc:
        assert '*2 failed' in doc[0].get_text()


def test_line_box_merge_does_not_merge_columns():
    result = visual.merge_line_boxes([pymupdf.Rect(0, 0, 10, 10),
                                     pymupdf.Rect(12, 0, 22, 10),
                                     pymupdf.Rect(80, 0, 90, 10)])
    assert len(result) == 2


def test_comparison_marks_shared_blocks_coarse_without_changing_source(tmp_path):
    source = tmp_path / 'source.pdf'
    output = tmp_path / 'comparison.pdf'
    with pymupdf.open() as doc:
        doc.new_page(width=400, height=500).insert_text((80, 120), 'Source paragraph.')
        doc.save(source)
    before = source.read_bytes()
    blocks, _ = visual.pdf_extractor.extract_blocks(str(source))
    chunks = [{'page': 1, 'blocks': [1]}, {'page': 1, 'blocks': [1]}]
    visual.comparison_pdf(source, output, blocks, chunks, 1)
    assert source.read_bytes() == before
    with pymupdf.open(output) as doc:
        text = doc[0].get_text()
        assert 'COARSE' in text and 'C0' in text and 'C1' in text
        assert 'Shared blocks' in text
        assert len(doc[0].get_drawings()) >= 4
