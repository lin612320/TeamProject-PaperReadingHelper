"""保守跨页桥接：不连接数据库，不替换原页内切片。"""
import copy

import pytest

from app.services.chunker import build_chunks


def block(page, text, y0, y1):
    return {"page": page, "order": 0, "text": text,
            "bbox_x0": .1, "bbox_x1": .9, "bbox_y0": y0, "bbox_y1": y1}


def example():
    return [block(1, "A method carefully evaluates the evidence and compares the findings across samples,", .65, .85),
            block(2, "where the subsequent analysis examines the results and reports the overall performance.", .1, .3)]


def test_bridge_has_two_page_sources_and_preserves_legacy_chunks():
    blocks = example()
    legacy = build_chunks(blocks)
    diagnostic = []
    actual = build_chunks(blocks, diagnostic=diagnostic, include_blocks=True)
    assert [c["page"] for c in actual] == [1, 1, 2]
    assert [c["chunk_index"] for c in actual] == [0, 1, 2]
    assert [{k: v for k, v in c.items() if k not in ("blocks", "chunk_index")}
            for c in (actual[0], actual[2])] == [
                {k: v for k, v in c.items() if k != "chunk_index"} for c in legacy]
    bridge = actual[1]
    assert len(actual) == 3
    assert [b["page"] for b in bridge["blocks"]] == [1, 2]
    assert [b["block_index"] for b in bridge["blocks"]] == [0, 1]
    assert [(b["bbox_y0"], b["bbox_y1"]) for b in bridge["blocks"]] == [(.65, .85), (.1, .3)]
    assert bridge["bbox_y0"] == .65 and bridge["page"] == 1
    assert bridge["content"] == blocks[0]["text"] + " " + blocks[1]["text"]
    assert [s["page"] for s in diagnostic[1]["spans"] if s["kind"] == "source"] == [1, 2]


def test_page_number_is_skipped_for_realistic_unfinished_sentence():
    blocks = example()
    blocks[0]["text"] = blocks[0]["text"][:-1] + " across the sequence"
    blocks.insert(1, block(1, "6", .94, .95))
    bridge = [c for c in build_chunks(blocks, include_blocks=True)
              if len({b["page"] for b in c["blocks"]}) == 2]
    assert len(bridge) == 1
    assert bridge[0]["content"].endswith(blocks[-1]["text"])


@pytest.mark.parametrize("change", ["finished", "heading", "geometry", "missing_bbox", "gap", "references", "footer", "footnote"])
def test_ambiguous_page_boundaries_are_not_joined(change):
    blocks = copy.deepcopy(example())
    if change == "finished":
        blocks[0]["text"] = blocks[0]["text"][:-1] + "."
    elif change == "heading":
        blocks[1]["text"] = "Introduction " + blocks[1]["text"]
    elif change == "geometry":
        blocks[1]["bbox_y0"] = .4
    elif change == "missing_bbox":
        blocks[0]["bbox_y1"] = None
    elif change == "gap":
        blocks[1]["page"] = 3
    elif change == "references":
        blocks.insert(0, block(1, "References", .1, .2))
    elif change == "footer":
        blocks.insert(1, block(1, "Journal footer", .92, .95))
    elif change == "footnote":
        blocks[0]["text"] = "4" + blocks[0]["text"]
    assert len(build_chunks(blocks, include_blocks=True)) == len(build_chunks(blocks))


def test_ingest_generated_bridge_survives_mocked_persistence_and_citation(monkeypatch):
    from app.db import chunks as db
    from app.services import ingest
    from app.services.RAG import _add_block_spans, _build_citations
    from test_chunk_block_persistence import FakeConnection

    conn = FakeConnection()
    monkeypatch.setattr(db, "get_connection", lambda: conn)
    monkeypatch.setattr(ingest.os.path, "isfile", lambda _: True)
    monkeypatch.setattr(ingest, "extract_blocks", lambda _: (example(), 2))

    class Vectors(list):
        shape = (3, 1)

    monkeypatch.setattr(ingest, "embed_texts", lambda texts: Vectors([[0.1] for _ in texts]))
    result = ingest.ingest_paper(7, "unused.pdf")
    assert result["chunkCount"] == 3
    chunk_id, row = conn.saved["chunks"][1]
    saved = [b for b in conn.saved["blocks"] if b[0] == chunk_id]
    assert [b[2] for b in saved] == [1, 2]

    class CitationCursor:
        def execute(self, sql, params=None):
            pass
        def fetchone(self):
            return ("chunk_block",)
        def fetchall(self):
            return [(b[0], b[2], b[4], b[5], b[6], b[7], b[8]) for b in saved]

    candidate = {"chunk_id": chunk_id, "page": row[2], "content": row[3],
                 "similarity": .9, "bbox_x0": row[5], "bbox_y0": row[6],
                 "bbox_x1": row[7], "bbox_y1": row[8]}
    _add_block_spans(CitationCursor(), [candidate])
    spans = _build_citations([candidate], 3)[0]["spans"]
    assert [s["page"] for s in spans] == [1, 2]
    assert [s["bboxY0"] for s in spans] == [.65, .1]


def test_double_column_bridge_joins_right_column_to_next_page_left_column():
    left_text = "A complete account of the residual method with sufficient evidence and detail, "
    previous = [
        {"page": 1, "order": 0, "text": left_text * 2, "bbox_x0": .08, "bbox_y0": .1, "bbox_x1": .46, "bbox_y1": .25},
        {"page": 1, "order": 1, "text": left_text * 2, "bbox_x0": .08, "bbox_y0": .3, "bbox_x1": .46, "bbox_y1": .45},
        {"page": 1, "order": 2, "text": left_text * 2, "bbox_x0": .08, "bbox_y0": .5, "bbox_x1": .46, "bbox_y1": .65},
        {"page": 1, "order": 3, "text": left_text * 2, "bbox_x0": .55, "bbox_y0": .2, "bbox_x1": .92, "bbox_y1": .35},
        {"page": 1, "order": 4, "text": left_text * 2, "bbox_x0": .55, "bbox_y0": .4, "bbox_x1": .92, "bbox_y1": .55},
        {"page": 1, "order": 5, "text": (left_text * 2) + "high-", "bbox_x0": .55, "bbox_y0": .78, "bbox_x1": .92, "bbox_y1": .94},
    ]
    following = [
        {"page": 2, "order": 0, "text": "way networks continue the unfinished sentence with enough prose to pass the conservative minimum length and remain plain text rather than a heading.", "bbox_x0": .08, "bbox_y0": .05, "bbox_x1": .46, "bbox_y1": .18},
        {"page": 2, "order": 1, "text": left_text * 2, "bbox_x0": .08, "bbox_y0": .25, "bbox_x1": .46, "bbox_y1": .4},
        {"page": 2, "order": 2, "text": left_text * 2, "bbox_x0": .08, "bbox_y0": .45, "bbox_x1": .46, "bbox_y1": .6},
        {"page": 2, "order": 3, "text": left_text * 2, "bbox_x0": .55, "bbox_y0": .15, "bbox_x1": .92, "bbox_y1": .3},
        {"page": 2, "order": 4, "text": left_text * 2, "bbox_x0": .55, "bbox_y0": .35, "bbox_x1": .92, "bbox_y1": .5},
        {"page": 2, "order": 5, "text": left_text * 2, "bbox_x0": .55, "bbox_y0": .55, "bbox_x1": .92, "bbox_y1": .7},
    ]
    actual = build_chunks(previous + following, include_blocks=True)
    bridges = [c for c in actual if len({b["page"] for b in c["blocks"]}) == 2]
    assert len(bridges) == 1
    bridge = bridges[0]
    assert "highway networks" in bridge["content"]
    assert "high- way" not in bridge["content"]
    assert [b["page"] for b in bridge["blocks"]] == [1, 2]
    assert bridge["blocks"][0]["bbox_x0"] > .5
    assert bridge["blocks"][1]["bbox_x1"] < .5


def test_existing_page_overlap_is_unchanged():
    blocks = [block(1, "A" * 650, .1, .3), block(1, "B" * 100, .4, .6)] + example()[1:]
    plain = build_chunks(blocks)
    enriched = build_chunks(blocks, include_blocks=True)
    assert [{k: v for k, v in c.items() if k != "blocks"} for c in enriched] == plain
    assert enriched[1]["content"].startswith("A" * 100 + "\n\n")
    assert len(enriched[1]["blocks"]) == 2
