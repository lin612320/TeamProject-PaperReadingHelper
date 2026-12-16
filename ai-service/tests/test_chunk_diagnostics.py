"""Diagnostic spans must describe the actual production chunks."""
import pytest

from app.services.chunker import build_chunks


def block(order, text, page=1, bbox=True):
    return {"page": page, "order": order, "text": text,
            "bbox_x0": .1 if bbox else None, "bbox_y0": .1 if bbox else None,
            "bbox_x1": .8 if bbox else None, "bbox_y1": .2 if bbox else None}


def test_trace_reconstructs_sources_and_overlaps():
    blocks = [block(0, "A" * 650 + "\n\n" + "B" * 80),
              block(1, "B" * 80 + "\n\n" + "C" * 1500),
              block(0, "D" * 50, page=2, bbox=False)]
    trace = []
    actual = build_chunks(blocks, diagnostic=trace)
    assert actual == build_chunks(blocks)
    assert len(trace) == len(actual)
    paragraph_map = {(b['page'], b['order'] + 1, i): p.strip()
                     for b in blocks for i, p in enumerate(b['text'].split('\n\n'), 1)}
    for chunk, record in zip(actual, trace):
        assert record['chunk_index'] == chunk['chunk_index']
        pos = 0
        for span in record['spans']:
            assert span['start'] == pos
            text = chunk['content'][span['start']:span['end']]
            if span['kind'] == 'separator':
                assert text in ('\n', '\n\n')
            else:
                para = paragraph_map[(chunk['page'], span['block'], span['paragraph'])]
                assert text == para[span['paragraph_start']:span['paragraph_end']]
                assert span['overlap'] == (span['end'] <= record['overlap_length'])
            pos = span['end']
        assert pos == len(chunk['content'])
    assert any(0 < span['paragraph_start'] for rec in trace for span in rec['spans']
               if span['kind'] == 'source' and span['overlap'])
    assert trace[-1]['overlap_length'] == 0


@pytest.mark.parametrize('value', [None, 'missing', 'invalid'])
def test_optional_order_does_not_break_chunking(value):
    item = block(0, 'Example paragraph with meaningful content.')
    if value == 'missing':
        del item['order']
    else:
        item['order'] = value
    normal = build_chunks([item])
    trace = []
    assert build_chunks([item], diagnostic=trace) == normal
    assert trace[0]['spans'][0]['block'] == 1
