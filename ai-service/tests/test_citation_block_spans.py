"""#161 的引用多框和旧库回退。"""
from app.services.RAG import _add_block_spans, _build_citations


class Cursor:
    def __init__(self, exists=True, rows=()):
        self.exists = exists
        self.rows = rows
        self.calls = []

    def execute(self, sql, params=None):
        self.calls.append((sql, params))

    def fetchone(self):
        return ("chunk_block" if self.exists else None,)

    def fetchall(self):
        return self.rows


def chunk():
    return {"chunk_id": 7, "page": 1, "content": "A complete sentence describing a useful method.",
            "similarity": .9, "bbox_x0": .1, "bbox_y0": .1, "bbox_x1": .8, "bbox_y1": .8}


def test_multi_page_spans_flow_into_citation():
    rows = [(7, 1, .1, .2, .4, .3, "block"),
            (7, 2, .5, .6, .9, .8, "precise")]
    cursor = Cursor(rows=rows)
    first, duplicate = chunk(), chunk()
    _add_block_spans(cursor, [first, duplicate])
    assert first["spans"] == duplicate["spans"]
    assert cursor.calls[1][1] == ([7],)
    spans = _build_citations([first], 3)[0]["spans"]
    assert [span["page"] for span in spans] == [1, 2]
    assert spans[1]["bboxX0"] == .5


def test_missing_table_or_coordinates_preserve_single_box_fallback():
    missing = chunk()
    _add_block_spans(Cursor(exists=False), [missing])
    assert "spans" not in _build_citations([missing], 3)[0]
    incomplete = chunk()
    _add_block_spans(Cursor(rows=[(7, 1, None, None, None, None, None)]), [incomplete])
    citation = _build_citations([incomplete], 3)[0]
    assert "spans" not in citation
    assert citation["bboxX0"] == .1


def test_no_candidates_skips_database_queries():
    cursor = Cursor()
    assert _add_block_spans(cursor, []) == []
    assert cursor.calls == []
