"""#161 可选的 chunk 来源块信息，不改变现有切片。"""
from app.services.chunker import build_chunks


def block(page, order, text, bbox=True):
    return {"page": page, "order": order, "text": text,
            "bbox_x0": 0.1 if bbox else None, "bbox_y0": 0.2 if bbox else None,
            "bbox_x1": 0.8 if bbox else None, "bbox_y1": 0.3 if bbox else None}


def test_block_sources_preserve_chunks_and_deduplicate_paragraphs():
    inputs = [block(1, 0, "A" * 100 + "\n\n" + "B" * 100),
              block(1, 1, "C" * 100)]
    plain = build_chunks(inputs)
    enriched = build_chunks(inputs, include_blocks=True)
    assert [{k: v for k, v in c.items() if k != "blocks"} for c in enriched] == plain
    assert [b["reading_order"] for b in enriched[0]["blocks"]] == [0, 1]
    assert [b["block_index"] for b in enriched[0]["blocks"]] == [0, 1]
    assert enriched[0]["blocks"][0]["bbox_x0"] == 0.1


def test_overlap_keeps_source_block_and_pages_are_independent():
    inputs = [block(1, 0, "A" * 650), block(1, 1, "B" * 100),
              block(2, 0, "C" * 100, bbox=False)]
    chunks = build_chunks(inputs, include_blocks=True)
    assert [b["reading_order"] for b in chunks[1]["blocks"]] == [0, 1]
    assert all(b["page"] == 1 for b in chunks[1]["blocks"])
    assert chunks[-1]["blocks"][0]["page"] == 2
    assert chunks[-1]["blocks"][0]["bbox_mode"] is None


def test_hard_split_keeps_same_source_once_per_chunk():
    chunks = build_chunks([block(1, 0, "A" * 1500)], include_blocks=True)
    assert len(chunks) > 1
    assert all(len(c["blocks"]) == 1 for c in chunks)
    assert all(c["blocks"][0]["reading_order"] == 0 for c in chunks)
